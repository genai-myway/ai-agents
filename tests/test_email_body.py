import unittest
import base64

from composio_agent.email_body import compact_message, extract_email_text


class EmailBodyTests(unittest.TestCase):
    def test_nested_full_payload(self):
        encoded = base64.urlsafe_b64encode(b"Hello from MIME").decode().rstrip("=")
        response = {"data": {"response": {"data": {
            "id": "abc", "payload": {"mimeType": "multipart/alternative", "parts": [
                {"mimeType": "text/plain", "body": {"data": encoded}}
            ]}
        }}}}
        self.assertEqual(
            compact_message(response, message_id="abc"),
            {"messageId": "abc", "body": "Hello from MIME"},
        )

    def test_missing_body_reports_keys_only(self):
        with self.assertRaisesRegex(ValueError, "format='full'"):
            compact_message({"data": {"id": "abc", "snippet": "private text"}})

    def test_compact_message(self):
        result = compact_message({
            "successful": True,
            "data": {
                "messageId": "abc",
                "messageText": "<html><body><p>Hello</p></body></html>",
                "payload": {"headers": ["unused"]},
            },
        })
        self.assertEqual(result, {"messageId": "abc", "body": "Hello"})

    def test_wrapped_fetch(self):
        from langchain_core.tools import StructuredTool
        from composio_agent.gmail_tools import make_gmail_tools

        def fetch(message_id: str) -> dict:
            return {"data": {"messageId": message_id, "messageText": "<p>Hello</p>"}}

        tool = StructuredTool.from_function(
            fetch, name="GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID", description="Fetch"
        )
        wrapped = make_gmail_tools([tool])[0]
        self.assertEqual(
            wrapped.invoke({"message_id": "abc"}),
            {"messageId": "abc", "body": "Hello"},
        )

    def test_removes_markup_hidden_content_and_footer(self):
        html = """<html><head><style>p { color: red }</style></head><body>
        <div style="display:none">Preview noise</div>
        <h1>Order confirmed</h1><p>Item: <b>Vada Pav</b></p>
        <p>Total: ₹116.53</p><p>Was this email useful?</p>
        <p>Unsubscribe</p></body></html>"""
        self.assertEqual(
            extract_email_text(html),
            "Order confirmed\nItem: Vada Pav\nTotal: ₹116.53",
        )

    def test_footer_can_be_preserved(self):
        self.assertIn(
            "Was this email useful?",
            extract_email_text(
                "<p>Hello</p><p>Was this email useful?</p>", strip_footer=False
            ),
        )


if __name__ == "__main__":
    unittest.main()
