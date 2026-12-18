# Gmail email efficiency skill

Use a metadata-first workflow to keep large email bodies out of the model
context unless the user's task depends on message content.

1. Start with `GMAIL_FETCH_EMAILS` to search and identify candidate messages.
   The wrapper leaves Composio's payload setting at its action default unless
   explicitly supplied, then returns message IDs, senders, subjects, timestamps,
   and labels when available. Only schema-supported inputs are forwarded.
2. Use sender, subject, date, labels, previews, and message IDs for tasks such
   as listing, filtering, deleting, archiving, or marking messages. Do not fetch
   bodies for those tasks.
3. If the user asks what an email says, requests a summary or detail extraction,
   or needs a content-aware reply, use `GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID` for
   only the shortlisted message IDs.
4. Fetch only as many messages as needed to answer. Do not hydrate every result
   from a broad search.
5. Do not infer body contents from metadata or claim a message matches a
   body-based condition unless you fetched that message.
