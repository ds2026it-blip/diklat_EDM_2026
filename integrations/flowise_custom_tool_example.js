// Flowise Custom Tool example (UNTESTED: Node.js and Flowise are not installed in this environment).
// Tool name: ask_hr_policy   Input schema: question (string), role (string, optional)
const res = await fetch('http://localhost:8088/agent/ask', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ question: $question, role: $role || 'employee', include_trace: false })
});
if (!res.ok) return `API error: HTTP ${res.status}`;
const d = await res.json();
return `${d.answer}\n\nCitations:\n${d.citations.map(c => '- ' + c.citation_label).join('\n')}\n\n${d.limitations}`;
