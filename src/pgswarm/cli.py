"""Command line interface: pgswarm migrate | ingest | search | ask | eval | serve."""

import argparse
from pathlib import Path

from pgswarm.config import get_settings
from pgswarm.db import connect, migrate
from pgswarm.evaluation import run_evaluation
from pgswarm.ingest.pipeline import ingest_markdown
from pgswarm.llm import build_embedder, build_llm
from pgswarm.retrieval import make_search, search_docs
from pgswarm.sandbox import run_sql
from pgswarm.swarm import run_swarm

DEFAULT_DOC = Path("data/pgvector/README.md")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pgswarm")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="apply database migrations")
    ingest = sub.add_parser("ingest", help="chunk, embed and store a markdown file")
    ingest.add_argument("path", type=Path, nargs="?", default=DEFAULT_DOC)
    ingest.add_argument("--source", default="pgvector README")
    search = sub.add_parser("search", help="semantic search over the ingested documents")
    search.add_argument("query")
    search.add_argument("-k", type=int, default=5)
    ask = sub.add_parser("ask", help="run the agent swarm on a question")
    ask.add_argument("question")
    ask.add_argument("--no-code", action="store_true", help="skip the programmer agent")
    ev = sub.add_parser("eval", help="measure retrieval, verifier and end-to-end quality")
    ev.add_argument("--mode", choices=["retrieval", "verifier", "swarm", "all"], default="all")
    ev.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    ev.add_argument("--verifier-cases", type=Path, default=Path("eval/verifier_cases.jsonl"))
    ev.add_argument("--out", type=Path, default=Path("docs/eval-results.md"))
    ev.add_argument("--repeat", type=int, default=1, help="runs per question (swarm mode)")
    ev.add_argument("--types", default="fact,code,unanswerable", help="question types (swarm mode)")
    serve = sub.add_parser("serve", help="start the web UI and HTTP API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.command == "serve":
        import uvicorn

        from pgswarm.api import create_default_app

        uvicorn.run(create_default_app(settings), host=args.host, port=args.port)
        return 0
    with connect(settings.database_url) as conn:
        if args.command == "migrate":
            print("applied:", ", ".join(migrate(conn)) or "nothing to do")
        elif args.command == "ingest":
            result = ingest_markdown(
                conn, build_embedder(settings), args.path, args.source, settings.embed_model
            )
            print("unchanged, skipped" if result.skipped else f"ingested {result.chunks} chunks")
        elif args.command == "search":
            embedder = build_embedder(settings)
            for rank, hit in enumerate(search_docs(conn, embedder, args.query, args.k), 1):
                print(f"#{rank} {hit.citation}  (distance {hit.distance:.4f})")
                print("   " + hit.content[:300].replace("\n", " ") + "\n")
        elif args.command == "ask":
            embedder = build_embedder(settings)
            outcome = run_swarm(
                args.question,
                llm=build_llm(settings),
                verifier_llm=build_llm(settings, think=settings.verifier_think),
                search=make_search(settings.database_url, embedder),
                sandbox=lambda sql: run_sql(settings.sandbox_database_url, sql),
                max_steps=settings.max_agent_steps,
                with_code=not args.no_code,
            )
            print(outcome.report, "\n\n--- trace ---")
            for e in outcome.events:
                print(
                    f"{e['start_ms']:>7} ms  {e['agent']:<10} {e['kind']:<5} "
                    f"{e['name']:<12} {e['duration_ms']} ms"
                )
        else:
            text = run_evaluation(
                args.mode,
                args.questions,
                args.verifier_cases,
                args.out,
                settings,
                args.repeat,
                tuple(args.types.split(",")),
            )
            print(text, f"\nwritten to {args.out}")
    return 0
