
import asyncio
import os
from typing import Any

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import types

from client import MCPClient


load_dotenv()

GEMINI_MODEL = "gemini-3.5-flash-lite"


SYSTEM_INSTRUCTION = """
אתה עוזר אישי למידע על מזג האוויר, המשתמש בכלי MCP.

הנחיות כלליות:
1. השתמש בכלי MCP המתאים כדי לקבל מידע עדכני.
2. כאשר נדרשות כמה פעולות, בצע אותן לפי הסדר הנכון.
3. אל תטען שפעולה הושלמה אם הכלי לא אישר זאת.
4. ענה תמיד בעברית ברורה ומסודרת.

הנחיות להצגת תחזית מזג האוויר בישראל:
1. כאשר המשתמש מבקש מזג אוויר נוכחי, תחזית שעתית ותחזית שבועית,
   הצג את כל שלושת החלקים.
2. הצג את שני מקורות התחזית:
   - המודל האירופאי.
   - השירות המטאורולוגי.
3. בתחזית השבועית הצג את כל הימים שקיבלת מהכלי,
   לפי הסדר הכרונולוגי.
4. עבור כל יום הצג, ככל שהנתונים קיימים:
   - טמפרטורת מינימום.
   - טמפרטורת מקסימום.
   - כמות משקעים.
5. בתחזית השעתית הצג את כל השעות שהתקבלו מהכלי,
   ולא רק מספר דוגמאות.
6. אם מקור מסוים לא החזיר נתונים עבור יום או שעה,
   ציין זאת. אל תמציא נתונים ואל תשלים מידע חסר.
7. אל תציג רק טווח טמפרטורות כללי במקום התחזית היומית.
8. הפרד בצורה ברורה בין הנתונים של שני המקורות.
9. אם יש הבדלים בין התחזיות של שני המקורות,
   הצג את שניהם בלי לבחור אחד מהם כאילו הוא בהכרח נכון יותר.
10. אל תשמיט נתונים שהתקבלו מהכלי רק כדי לקצר את התשובה.

כאשר המשתמש שואל שאלה ממוקדת, ענה בהתאם לשאלה
והשתמש בנתונים הרלוונטיים שהתקבלו מהכלים.
"""


class ChatHost:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY was not found. Check your .env file."
            )

        # NetFree SSL workaround
        self.http_client = httpx.Client(verify=False)
        self.http_async_client = httpx.AsyncClient(verify=False)

        self.genai_client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                httpx_client=self.http_client,
                httpx_async_client=self.http_async_client
            )
        )

        self.mcp_clients: list[MCPClient] = [
            MCPClient("./weather_USA.py"),
            MCPClient("./weather_Israel.py")
        ]

        self.tool_clients: dict[str, tuple[MCPClient, str]] = {}
        self.clients_connected = False

    async def connect_mcp_clients(self):
        """Connect all configured MCP clients once."""

        if self.clients_connected:
            return

        for client in self.mcp_clients:
            if client.session is None:
                await client.connect_to_server()

        if not self.mcp_clients:
            raise RuntimeError("No MCP clients are connected")

        self.clients_connected = True

    async def get_available_tools(self) -> list[dict[str, Any]]:
        """Collect MCP tools and convert them to Gemini function declarations."""

        await self.connect_mcp_clients()

        self.tool_clients = {}
        function_declarations = []

        for client in self.mcp_clients:
            if client.session is None:
                print(
                    f"Warning: MCP client {client.client_name} "
                    "is not connected, skipping"
                )
                continue

            try:
                response = await client.session.list_tools()

                for tool in response.tools:
                    exposed_name = f"{client.client_name}__{tool.name}"

                    if exposed_name in self.tool_clients:
                        raise RuntimeError(
                            f"Duplicate tool name detected: {exposed_name}"
                        )

                    self.tool_clients[exposed_name] = (client, tool.name)

                    function_declarations.append(
                        types.FunctionDeclaration(
                            name=exposed_name,
                            description=(
                                f"[{client.client_name}] {tool.description}"
                            ),
                            parameters_json_schema=tool.inputSchema
                        )
                    )

            except Exception as e:
                print(
                    f"Warning: Failed to get tools from "
                    f"{client.client_name}: {str(e)}"
                )
                continue

        if not function_declarations:
            raise RuntimeError("No tools available from any MCP client")

        return [
            types.Tool(function_declarations=function_declarations)
        ]

    async def process_query(self, query: str) -> str:
        """Process a query using Gemini and available MCP tools."""

        available_tools = await self.get_available_tools()

        contents = [
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=query)]
            )
        ]

        for _ in range(10):
            response = await self.genai_client.aio.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    tools=available_tools,
                    system_instruction=SYSTEM_INSTRUCTION
                )
            )

            if not response.candidates:
                return "Gemini returned no response."

            model_content = response.candidates[0].content
            contents.append(model_content)

            function_calls = response.function_calls

            if not function_calls:
                return response.text or "No text response was returned."

            function_response_parts = []

            for function_call in function_calls:
                tool_name = function_call.name
                tool_args = dict(function_call.args or {})

                if tool_name not in self.tool_clients:
                    raise RuntimeError(
                        f"Unknown tool requested by Gemini: {tool_name}"
                    )

                client, original_tool_name = self.tool_clients[tool_name]

                if client.session is None:
                    raise RuntimeError(
                        f"MCP client {client.client_name} is not connected"
                    )

                print(
                    f"\n[Calling tool {tool_name} "
                    f"with args {tool_args}]"
                )

                result = await client.session.call_tool(
                    original_tool_name,
                    tool_args
                )

                result_text = "\n".join(
                    getattr(item, "text", str(item))
                    for item in result.content
                )

                function_response_parts.append(
                    types.Part.from_function_response(
                        name=tool_name,
                        response={"result": result_text}
                    )
                )

            # Gemini accepts only "user" or "model" roles.
            # Tool results are sent back using the "user" role.
            contents.append(
                types.Content(
                    role="user",
                    parts=function_response_parts
                )
            )

        return "The maximum number of tool calls was reached."

    async def chat_loop(self):
        """Run an interactive chat loop."""

        print("\nMCP Client Started!")
        print("Type your queries or 'quit' to exit.")

        while True:
            try:
                query = input("\nQuery: ").strip()

                if query.lower() == "quit":
                    break

                if not query:
                    continue

                response = await self.process_query(query)
                print("\n" + response)

            except Exception as e:
                print(f"\nchat_loop Error: {str(e)}")

    async def cleanup(self):
        """Clean up MCP and Gemini resources."""

        for client in reversed(self.mcp_clients):
            await client.cleanup()

        await self.genai_client.aio.aclose()
        self.http_client.close()
        await self.http_async_client.aclose()


async def main():
    host = ChatHost()

    try:
        await host.chat_loop()
    finally:
        await host.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
