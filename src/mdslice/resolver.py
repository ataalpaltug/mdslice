"""Opt-in resolution of local Markdown links. External schemes are never fetched."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PureWindowsPath
from posixpath import normpath
from typing import TYPE_CHECKING, Iterator, Optional, Set
from urllib.parse import unquote, urlsplit

if TYPE_CHECKING:
    from .models import LocatedLink, MarkdownDocument


class LinkStatus(str, Enum):
    OK = "ok"
    MISSING_FILE = "missing_file"
    MISSING_ANCHOR = "missing_anchor"
    NEEDS_BASE = "needs_base"
    NEEDS_ROOT = "needs_root"
    UNCHECKED_FRAGMENT = "unchecked_fragment"
    UNREADABLE = "unreadable"
    INVALID = "invalid"


@dataclass(frozen=True)
class ResolvedLink:
    link: LocatedLink
    path: Optional[Path]
    fragment: str
    status: LinkStatus


def _anchors(doc: MarkdownDocument) -> Set[str]:
    names = {node.anchor for root in doc.heading_tree(nested=True) for node in root.walk()}
    names.update(node.text for node in doc._inline_nodes("anchor"))
    return names


def resolve_local_links(
    doc: MarkdownDocument, *, base_dir: Optional[Path] = None, root: Optional[Path] = None, images: bool = True
) -> Iterator[ResolvedLink]:
    from .main import parse_markdown_file

    origin = doc.path.resolve() if doc.path else None
    base = Path(base_dir) if base_dir is not None else origin.parent if origin else None
    cache = {}
    for link in doc._located(("link", "image") if images else ("link",)):
        target = None
        fragment = ""
        try:
            url = urlsplit(link.url)
            path = unquote(url.path)
            fragment = unquote(url.fragment)
            if url.scheme or url.netloc or PureWindowsPath(path).drive or path.startswith(("//", "\\\\")):
                continue
            if not path:
                target = origin
            elif path.startswith("/"):
                if root is None:
                    yield ResolvedLink(link, None, fragment, LinkStatus.NEEDS_ROOT)
                    continue
                relative = normpath(path).lstrip("/")
                if PureWindowsPath(relative).drive or "\\" in relative:
                    yield ResolvedLink(link, None, fragment, LinkStatus.INVALID)
                    continue
                target = (Path(root) / relative).resolve()
            elif base is None:
                yield ResolvedLink(link, None, fragment, LinkStatus.NEEDS_BASE)
                continue
            else:
                target = (base / path).resolve()

            if path and not target.exists():
                status = LinkStatus.MISSING_FILE
            elif not fragment:
                status = LinkStatus.OK
            elif (
                path
                and target != origin
                and (not target.is_file() or target.suffix.lower() not in {".md", ".markdown", ".mdown", ".mkd"})
            ):
                status = LinkStatus.UNCHECKED_FRAGMENT
            else:
                if target not in cache:
                    cache[target] = _anchors(doc if target == origin else parse_markdown_file(target))
                status = LinkStatus.OK if fragment in cache[target] else LinkStatus.MISSING_ANCHOR
        except UnicodeDecodeError:
            status = LinkStatus.UNREADABLE
        except ValueError:
            status = LinkStatus.INVALID
        except (OSError, RuntimeError):
            status = LinkStatus.UNREADABLE
        yield ResolvedLink(link, target, fragment, status)
