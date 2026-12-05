# Campus Support Agents

INFO 520 (Data Communication) capstone project.

## What is this?

A small team of AI "agents" (programs that can read a question, decide what to do, and use tools) that answer student support questions together. It runs on Google Cloud.

- **Coordinator agent**: reads the student's question and decides which helper should answer it.
- **Advising agent**: course and schedule questions.
- **IT agent**: Wi-Fi, passwords, and help-desk tickets.
- **Library / events agent**: library resources and campus events.

## Key pieces (plain English)

| Term | What it means here |
|------|--------------------|
| **ADK** | Google's Agent Development Kit, the Python library we use to build each agent. |
| **A2A** | "Agent-to-Agent", a standard way for one agent to send a task to another over the network. |
| **MCP** | "Model Context Protocol", a standard way for an agent to call a tool, like our calendar, ticket, and knowledge-base servers. |
| **Safety checker** | Blocks anything about money, grades, or health. Agents never act on those. |

## Data

All student data in this project is **fake** test data. No real student information is used.

## Status

Project setup. Code will be added step by step.

## Team

- Quang
- Partner (to be added)
