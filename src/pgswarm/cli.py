"""Command line interface: pgswarm migrate | ingest | search."""

import argparse
from pathlib import Path

from pgswarm.config import get_settings
from pgswarm.db import connect, migrate
from pgswarm.ingest.pipeline import ingest_markdown
from pgswarm.llm import build_embedder
from pgswarm.retrieval import search_docs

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
    args = parser.parse_args(argv)

    settings = get_settings()
    with connect(settings.database_url) as conn:
        if args.command == "migrate":
            print("applied:", ", ".join(migrate(conn)) or "nothing to do")
        elif args.command == "ingest":
            result = ingest_markdown(
                conn, build_embedder(settings), args.path, args.source, settings.embed_model
            )
            print("unchanged, skipped" if result.skipped else f"ingested {result.chunks} chunks")
        else:
            for rank, hit in enumerate(
                search_docs(conn, build_embedder(settings), args.query, args.k), 1
            ):
                print(f"#{rank} {hit.citation}  (distance {hit.distance:.4f})")
                print("   " + hit.content[:300].replace("\n", " ") + "\n")
    return 0
