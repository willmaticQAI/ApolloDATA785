"""APOLLO terminal UI (Textual). Chat on the left, "how APOLLO answered" trace on the right.

Run:  PYTHONPATH=src python -m apollo.tui     (needs `pip install textual` and a running model server)
"""
from __future__ import annotations

import json
import os

from rich.markup import escape
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Footer, Header, Input, Static

from .agent import QUERY_PROMPT, Agent
from .llm import LlamaServerLLM
from .retrieval import BM25Index
from .tools import ToolRegistry

TITLE = "APOLLO"
SUBTITLE = "Sports data and analytics agent  |  Ternary Bonsai 1.7B  |  local"
HELP = ("Ask about UNC football, men's or women's lacrosse: rosters, players, results, records, stat leaders, coaches.\n"
        "Examples:  Who led UNC football in rushing yards in 2026?   |   What was UNC men's lacrosse's record in 2025?")


def build_agent(url=None) -> Agent:
    llm = LlamaServerLLM(url=url or os.environ.get("APOLLO_SERVER_URL"))
    return Agent(llm, ToolRegistry(BM25Index([])), max_steps=3, use_guardrails=True, prompt=QUERY_PROMPT)


class ApolloApp(App):
    CSS = """
    Screen { background: #0b1b33; }
    Header { background: #13294B; color: white; }
    #main { height: 1fr; }
    #chat { width: 3fr; border: round #4B9CD3; padding: 0 1; background: #0e2240; scrollbar-size: 0 0; }
    #chat Static { margin-bottom: 1; }
    #trace { width: 2fr; border: round #4B9CD3; padding: 0 1; background: #0e2240; scrollbar-size: 0 0; }
    Input { border: round #4B9CD3; background: #0e2240; }
    Footer { background: #13294B; }
    """
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [("ctrl+c", "quit", "Quit"), ("ctrl+l", "clear", "Clear")]
    TITLE = TITLE
    SUB_TITLE = SUBTITLE

    def __init__(self, agent: Agent | None = None):
        super().__init__()
        self.agent = agent or build_agent()
        self.busy = False

    def compose(self) -> ComposeResult:
        yield Header(icon="")
        with Horizontal(id="main"):
            yield VerticalScroll(id="chat")
            yield Static("", id="trace")
        yield Input(placeholder="Ask APOLLO a sports data question...  (Enter to send)")
        yield Footer()

    def on_mount(self) -> None:
        self.say(f"[#4B9CD3]{escape(HELP)}[/]")
        self.query_one("#trace", Static).update("[b #4B9CD3]How APOLLO answered[/]\n\n[dim]Tool calls and how each question was interpreted will appear here.[/]")
        self.query_one(Input).focus()

    def say(self, markup: str) -> Static:
        chat = self.query_one("#chat", VerticalScroll)
        w = Static(markup)
        chat.mount(w)
        chat.scroll_end(animate=False)
        return w

    def action_clear(self) -> None:
        self.query_one("#chat", VerticalScroll).remove_children()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        q = event.value.strip()
        if not q or self.busy:
            return
        event.input.value = ""
        self.busy = True
        self._last_q = self.say(f"[b white]You[/]  {escape(q)}")
        self.query_one("#trace", Static).update("[b #4B9CD3]How APOLLO answered[/]\n\n[dim]Working...[/]")
        self.ask(q)

    @work(thread=True)
    def ask(self, q: str) -> None:
        try:
            tr = self.agent.run(q)
            self.call_from_thread(self.show, tr)
        except Exception as e:  # model server down, etc.
            self.call_from_thread(self.show_error, str(e))

    def show_error(self, msg: str) -> None:
        self.say(f"[b red]Error[/]  {escape(msg)}")
        self.busy = False

    def show(self, tr) -> None:
        lines = ["[b #4B9CD3]How APOLLO answered[/]", ""]
        if tr.refused:
            lines.append("[b]Guardrail[/]  request declined before any tool ran")
        for i, st in enumerate(tr.steps, 1):
            args = json.dumps(st.get("arguments", {}))
            lines.append(f"[b]Step {i}[/]  tool [#F2A93B]{escape(str(st['tool']))}[/]")
            lines.append(f"[dim]{escape(args[:120])}[/]")
            res = st.get("result")
            if isinstance(res, dict) and res.get("interpreted_as"):
                ia = res["interpreted_as"]
                lines.append("[b]Interpreted as[/]")
                for k in ("sport", "season", "intent", "opponent", "player", "stat"):
                    if ia.get(k) not in (None, ""):
                        lines.append(f"  {k}: [#4B9CD3]{escape(str(ia[k]))}[/]")
            if st.get("error"):
                lines.append(f"[red]error: {escape(st['error'][:100])}[/]")
            lines.append("")
        if not tr.steps and not tr.refused:
            lines.append("[dim]No tool needed[/]")
        lines.append(f"[dim]latency {tr.latency_s:.1f}s  |  tool calls {tr.attempted_calls}[/]")
        self.query_one("#trace", Static).update("\n".join(lines))
        self.say(f"[b #F2A93B]APOLLO[/]  {escape(tr.answer.replace(chr(42) * 2, '').strip())}")
        if getattr(self, "_last_q", None) is not None:  # keep the question in view above the answer
            self.query_one("#chat", VerticalScroll).scroll_to_widget(self._last_q, top=True, animate=False)
        self.busy = False


def main() -> None:
    ApolloApp().run()


if __name__ == "__main__":
    main()
