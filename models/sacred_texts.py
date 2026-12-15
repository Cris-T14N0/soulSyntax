"""Unified interface for several sacred-text APIs.

This module is the public facade and command-line entry point for the
providers implemented in ``models.books``. It re-exports the ``Book`` and
``Passage`` models, the ``Provider`` base class, the ``ProviderError``
exception and the ``provider_from_api_url`` factory so existing imports
keep working.

It can also be run directly from the command line (religion ids come from
``religions.json``):
    python -m models.sacred_texts providers
    python -m models.sacred_texts books 1
    python -m models.sacred_texts chapters 1 JHN
    python -m models.sacred_texts read 1 JHN 3
"""

from __future__ import annotations

import sys

from models.books import Book, Passage, Provider, ProviderError, provider_from_api_url


def _provider_for_religion_id(religion_id: int) -> Provider | None:
    """Devolve o provedor associado ao id de uma tradição do religions.json."""
    from models.religion import Religion

    religion = Religion.get(religion_id)
    if religion is None:
        return None
    return religion.provider


def _print_providers() -> int:
    """Lista as tradições de religions.json e o provedor de cada uma."""
    from models.religion import Religion

    religions = [Religion(data) for data in Religion.all()]
    if not religions:
        print("No religions found in religions.json.")
        return 1
    for religion in religions:
        provider = religion.provider
        if provider is None:
            print(f"{religion.id:<3} {religion.name} -> (no provider)")
        else:
            print(f"{religion.id:<3} {religion.name} -> {provider.name}  ({provider.docs})")
    return 0


def _cli(argv: list[str]) -> int:
    if not argv or argv[0] == "providers":
        return _print_providers()

    cmd, *args = argv
    if cmd not in {"books", "chapters", "read"}:
        print(__doc__)
        return 1
    if not args:
        print(f"Missing religion id for command: {cmd}")
        return 1
    try:
        religion_id = int(args[0])
    except ValueError:
        print(f"Invalid religion id: {args[0]}")
        return 1

    provider = _provider_for_religion_id(religion_id)
    if provider is None:
        print(f"No provider configured for religion id: {religion_id}")
        return 1

    rest = args[1:]
    try:
        if cmd == "books":
            for book in provider.list_books():
                print(f"{book.id}\t{book.title}")
        elif cmd == "chapters":
            if not rest:
                print("Usage: chapters <religion_id> <book_id>")
                return 1
            print(" ".join(provider.list_chapters(rest[0])))
        else:
            if len(rest) < 2:
                print("Usage: read <religion_id> <book_id> <chapter>")
                return 1
            for passage in provider.get_chapter(rest[0], rest[1]):
                print(f"[{passage.ref}] {passage.text}")
    except ProviderError as err:
        print(f"Error: {err}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
