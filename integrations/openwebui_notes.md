# Open-WebUI → Day-2B API (NOT tested in this environment)

The API endpoints `/v1/models` and `/v1/chat/completions` were tested with `requests`
(see `app/13_run_api_smoke_test.py --url ...`). Open-WebUI itself was not installed here.

1. Admin Settings → Connections → OpenAI API → add connection
   - URL: `http://<api-host>:8088/v1`  (from a Docker container use `http://host.docker.internal:8088/v1`)
   - API key: any non-empty string (the API does not check it)
2. Model: `day2b-agentic-document-intelligence`
3. **Turn streaming off** for this model (Advanced Params → Stream Chat Response = Off). `stream=true` returns HTTP 400.
4. Role: put `USER_ROLE=manager` in the model's system prompt, or start a message with `[role=manager]`. Default is `employee`.

Warning: the role is chosen by whoever types it. This is NOT access control. Put real authentication
(SSO / API gateway that sets the role) in front before using real data.

---

# Open-WebUI → MCP server Day-3 (tested 9-10 Dec 2026)

Open-WebUI v0.14.0 in Docker (`127.0.0.1:3000`), LLM `Qwen/Qwen3-8B-AWQ` from the Day-1 vLLM endpoint.
Connection: Admin Panel → Settings → External Tools → MCP (Streamable HTTP) →
`http://host.docker.internal:8090/mcp`. The MCP server must listen on the Docker bridge:
`MCP_USER_ROLE=employee python app/base_mcp_server.py --transport http --host 172.17.0.1 --port 8090`.

## Keeping answers inside the RAG context

Observed problem: with only the tool attached, the chat model mixed in its own knowledge (Indonesian labour
law, other companies' practice, English answers, invented links, "sick leave = Casual Leave"). A chat client
lets its model answer freely; the MCP server cannot force it. Two layers:

1. **Server (any client):** `GROUNDING_RULE` is in the server instructions, both tool descriptions and every
   `search_policy_documents` result (`usage_rule`). Tells the model to answer only from passages, say
   "Saya tidak tahu" otherwise, and to search with English keywords (the manual is English).
2. **Model preset (Open-WebUI):** Workspace → Models → New model. Base model Qwen; paste
   `prompts/openwebui_system_prompt.txt` as System Prompt; Advanced Params: Function Calling = Native,
   Temperature 0.2; attach the MCP tool under Tools. Chat with this preset, not the bare base model.

Setup pitfall (10 Dec 2026): registering the MCP connection under Admin → External Tools is not enough. The
model preset (or each chat, via the + / Tools toggle) must also have the tool attached, otherwise the model
gets no tools, never calls the server, and with this system prompt answers "Saya tidak tahu" to everything.
Also switch off Web Search, Code Interpreter, Terminal, Image/Video generation and Memory on the preset.
Check: the audit log must show `mcp:search_policy_documents` rows from the chat (seen at 11:08:34, query
"paternity leave", role employee).

Measured with an Open-WebUI-style tool loop against Qwen3-8B (4 questions each, see
`materi_kursus/langkah_pengerjaan/hari_4_langkah_pengerjaan.md`): server rule alone removes the free
Indonesian-law answer; server rule + preset also gives Indonesian answers with real citations and "tidak tahu"
for topics missing from the 15 knowledge objects. This is prompt-level control, not a guarantee. For a hard
lock, expose only `ask_policy` (its output is already guarded) or use the Day-2B `/v1/chat/completions` endpoint.
