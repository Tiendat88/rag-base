---
name: add-tool
description: Give the assistant a new ability, such as looking up a live system, comparing two documents or a calculation. Use for "it should also be able to…", "add a tool", "connect to our CRM".
---

# Add a tool

Tools live in `src/ragbase/tools.py` and serve both the agent and MCP.

First check that it is a tool that is missing. Finding something better is search; phrasing is the prompt.

1. **Describe it in `SPECS`:** what it returns and when to use it, in two sentences. The model chooses by this text alone.
   Few arguments, each with an example.
2. **Write the method on `Notebook`** with the same name. It returns text for a model to read: the most useful first,
   and how to go on if there is more. If nothing is found, say so and say what does exist, so the next call can be right.
3. **Permissions:** pass `self.viewer`. Documents are read only through `search.py`. A tool for another system asks that
   system as this person, or checks a group first. A tool that shows everyone the same private data is a leak.
4. **Sources:** name documents with `self.key(…)`, never with a link.
5. **MCP:** add the same tool in `mcp_server.build`. Its arguments carry `document_id` instead of `source`.
6. **Label:** a line in `agent._label`, shown while the person waits.
7. **Test:** as in `tests/test_agent.py` with the scripted model, and in `tests/test_servers.py` for MCP. Include a person
   who may not see the data.

## Tools that change something

All tools here only read. Document text can contain instructions planted by someone, and a tool that sends, pays or
deletes would make them dangerous. If the person needs one: let the tool prepare a draft, and let a person press the
button in the interface. Never let the model confirm its own action.
