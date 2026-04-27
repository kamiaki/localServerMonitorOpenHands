# Agent Team — Development Project

This directory contains the development team agents for this project.

## Team Roles

| Agent | File | Role | Color |
|-------|------|------|-------|
| `project-manager` | `agents/project-manager.md` | 需求分析、任务分解、进度跟踪 | 🔵 Blue |
| `architect` | `agents/architect.md` | 架构设计、技术选型、技术决策 | 🟣 Purple |
| `backend-developer` | `agents/backend-developer.md` | 后端 API、数据库、业务逻辑 | 🟢 Green |
| `frontend-developer` | `agents/frontend-developer.md` | 前端 UI、组件、交互 | 🟡 Yellow |
| `code-reviewer` | `agents/code-reviewer.md` | 代码审查、质量把控 | 🟠 Orange |
| `qa-engineer` | `agents/qa-engineer.md` | 测试策略、质量保证 | 🔵 Cyan |
| `devops-engineer` | `agents/devops-engineer.md` | CI/CD、部署、基础设施 | 🔴 Red |

## How to Use

These agents are file-based sub-agents compatible with the OpenHands SDK.
To use them in your project:

```python
from openhands.sdk import Agent, Conversation
from openhands.sdk.tool import register_tool
from openhands.tools.delegate import DelegateTool

register_tool("DelegateTool", DelegateTool)

main_agent = Agent(
    llm=llm,
    tools=[Tool(name="DelegateTool")],
)

conversation = Conversation(
    agent=main_agent,
    workspace="/path/to/project",
)
```

Then activate agent delegation by registering file agents:

```python
from openhands.sdk.subagent import register_file_agents
register_file_agents("/path/to/project")
```

The orchestrator agent will automatically delegate tasks to the appropriate
sub-agent based on their `description` and `<example>` tags.

## Team Workflow

1. **Project Manager** receives request → breaks down tasks → assigns to team
2. **Architect** designs the solution → documents decisions
3. **Backend/Frontend Developers** implement features
4. **Code Reviewer** reviews the implementation
5. **QA Engineer** writes and runs tests
6. **DevOps Engineer** manages deployment
7. **Project Manager** reports progress
