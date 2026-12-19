"""Screen-to-Note & Error Clipper engine for ULTRON Desktop.

Captures the live screen (or accepts pasted code/error/lecture text), extracts
structured notes + explanation + flashcards using vision/text LLMs when available
(with a clean offline fallback), persists thumbnails and notes locally, and lets
Shannu promote flashcards straight into ULTRON's Personal Knowledge Base.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

VALID_CATEGORIES = ("error", "code", "lecture", "notes")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _detect_category(text: str, mode: str = "auto") -> str:
    if mode in VALID_CATEGORIES:
        return mode
    low = (text or "").lower()
    if any(
        tok in low
        for tok in (
            "traceback (most recent call last)",
            "exception",
            "syntaxerror",
            "typeerror",
            "valueerror",
            "keyerror",
            "attributeerror",
            "importerror",
            "modulenotfounderror",
            "segfault",
            "error:",
            "failed",
            "errno",
            "nullpointer",
            "exit code",
        )
    ):
        return "error"
    if any(
        tok in low
        for tok in (
            "def ",
            "class ",
            "function ",
            "const ",
            "import ",
            "return ",
            "select ",
            "public static",
            "#include",
        )
    ):
        return "code"
    if any(tok in low for tok in ("theorem", "lecture", "definition", "algorithm", "complexity", "module ", "unit ", "slide")):
        return "lecture"
    return "notes"


def _parse_json_object(raw_text: str) -> dict[str, Any] | None:
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, flags=re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(cleaned[start : end + 1])
            return obj if isinstance(obj, dict) else None
        except Exception:
            pass
    return None


def _normalize_flashcards(raw_cards: Any, fallback_q: str, fallback_a: str) -> list[dict[str, str]]:
    cards: list[dict[str, str]] = []
    if isinstance(raw_cards, list):
        for item in raw_cards[:8]:
            if isinstance(item, dict):
                q = str(item.get("q") or item.get("question") or "").strip()
                a = str(item.get("a") or item.get("answer") or "").strip()
                if q and a:
                    cards.append({"q": q, "a": a})
    if not cards and fallback_q and fallback_a:
        cards.append({"q": fallback_q.strip(), "a": fallback_a.strip()})
    return cards


def _image_to_jpeg_bytes(img: Any, max_width: int = 640, quality: int = 62) -> bytes:
    """Convert a PIL image to resized JPEG bytes."""
    work = img.convert("RGB") if hasattr(img, "convert") else img
    w, h = work.size
    if w > max_width and w > 0:
        new_h = max(1, int(round(h * (max_width / float(w)))))
        work = work.resize((max_width, new_h))
    buf = io.BytesIO()
    work.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def _default_capture() -> Any:
    try:
        from PIL import ImageGrab

        return ImageGrab.grab()
    except Exception as grab_exc:
        logger.debug("PIL ImageGrab failed (%s); trying pyautogui", grab_exc)
    import pyautogui

    return pyautogui.screenshot()


def _build_offline_text_note(title: str, raw_text: str, category: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    cat = _detect_category(raw_text, mode=category)
    first_line = lines[0] if lines else "Clipped note"
    note_title = (title or "").strip() or (first_line[:68] + ("..." if len(first_line) > 68 else ""))
    if cat == "error":
        last_line = lines[-1] if lines else first_line
        summary = f"Captured error: {last_line[:180]}"
        explanation = (
            f"Offline capture detected an error trace ({len(lines)} lines). "
            f"Key failure line: {last_line[:220]}. "
            "Check the bottom-most frame in your code first, verify types/imports/paths, "
            "or connect Gemini/Ollama for a deep AI fix."
        )
        flashcards = [
            {
                "q": f"What triggered '{note_title[:60]}'?",
                "a": last_line[:260],
            }
        ]
    else:
        snippet = " ".join(lines[:3])[:220]
        summary = snippet or note_title
        explanation = (
            f"Saved offline ({len(lines)} lines) under '{cat}'. "
            "Connect Gemini or a local Ollama model for automatic AI summaries and richer flashcards."
        )
        flashcards = [
            {
                "q": f"Key takeaway from: {note_title[:60]}?",
                "a": snippet or note_title,
            }
        ]
    return {
        "title": note_title,
        "category": cat,
        "extracted_text": (raw_text or "").strip(),
        "summary": summary,
        "explanation": explanation,
        "flashcards": flashcards,
        "provider": "offline",
    }


_VISION_PROMPT = (
    "Analyze this desktop screenshot for Shannu (a B.Tech CSE student & developer). "
    "Respond ONLY with a strict JSON object with keys: "
    '"title" (short concise string), '
    '"category" (one of "error", "code", "lecture", "notes"), '
    '"extracted_text" (verbatim error message, code snippet, or main slide text), '
    '"summary" (1-2 crisp sentences), '
    '"explanation" (actionable fix if error, explanation if code/lecture, or key insights), '
    '"flashcards" (array of 2-4 objects with "q" and "a" strings). '
    "Do not wrap in prose."
)


class ScreenClipperEngine:
    """Thread-safe screen & text clipper vault with optional vision LLM analysis."""

    def __init__(
        self,
        storage_path: Path,
        clips_dir: Path,
        capture_fn: Callable[[], Any] | None = None,
    ) -> None:
        self.storage_path = Path(storage_path)
        self.clips_dir = Path(clips_dir)
        self._capture_fn = capture_fn
        self._lock = threading.RLock()
        self._notes: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.storage_path.exists():
                self._notes = []
                return
            try:
                data = json.loads(self.storage_path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    self._notes = [item for item in data if isinstance(item, dict)]
                elif isinstance(data, dict) and isinstance(data.get("notes"), list):
                    self._notes = [item for item in data["notes"] if isinstance(item, dict)]
                else:
                    self._notes = []
            except Exception as exc:
                logger.warning("Failed to load screen notes vault: %s", exc)
                self._notes = []

    def _save(self) -> None:
        with self._lock:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            self.storage_path.write_text(
                json.dumps(self._notes, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    def _call_vision_llm(
        self,
        image_bytes: bytes,
        mode: str,
        prompt: str,
        active_window: str,
        brain: Any | None,
    ) -> tuple[dict[str, Any] | None, str]:
        if brain is None:
            return None, "offline"
        user_prompt = _VISION_PROMPT
        extra_bits = []
        if mode and mode != "auto":
            extra_bits.append(f"Focus mode: {mode}.")
        if active_window:
            extra_bits.append(f"Active window: {active_window}.")
        if prompt:
            extra_bits.append(f"User request: {prompt}.")
        if extra_bits:
            user_prompt = f"{_VISION_PROMPT}\nContext: {' '.join(extra_bits)}"

        for attr, provider_name in (("_gemini", "gemini"), ("_ollama", "ollama")):
            provider = getattr(brain, attr, None)
            if provider is None or not hasattr(provider, "generate_with_image"):
                continue
            try:
                raw = provider.generate_with_image(
                    prompt=user_prompt,
                    image_bytes=image_bytes,
                    mime_type="image/jpeg",
                )
                parsed = _parse_json_object(str(raw or ""))
                if parsed:
                    return parsed, provider_name
            except Exception as exc:
                logger.debug("Vision clipper %s call failed: %s", provider_name, exc)
        return None, "offline"

    def _call_text_llm(self, title: str, raw_text: str, category: str, brain: Any | None) -> tuple[dict[str, Any] | None, str]:
        if brain is None:
            return None, "offline"
        prompt = (
            "Convert this clipped text into a structured study/debug note for Shannu. "
            "Respond ONLY with strict JSON having keys: "
            '"title", "category" ("error"|"code"|"lecture"|"notes"), '
            '"summary", "explanation", "flashcards" ([{"q","a"}]).\n'
            f"Suggested title: {title or '(auto)'}\n"
            f"Suggested category: {category}\n"
            f"Text:\n{raw_text[:4000]}"
        )
        for attr, provider_name in (("_gemini", "gemini"), ("_ollama", "ollama")):
            provider = getattr(brain, attr, None)
            if provider is None or not hasattr(provider, "generate"):
                continue
            try:
                from core.brain import ChatMessage

                raw = provider.generate(
                    [ChatMessage(role="user", content=prompt)],
                    "You output ONLY strict JSON for study/debug notes.",
                )
                parsed = _parse_json_object(str(raw or ""))
                if parsed:
                    return parsed, provider_name
            except Exception as exc:
                logger.debug("Text clipper %s call failed: %s", provider_name, exc)
        return None, "offline"

    def capture_and_clip(
        self,
        mode: str = "auto",
        prompt: str = "",
        brain: Any | None = None,
        active_window: str = "",
    ) -> dict[str, Any]:
        """Capture the screen, save a thumbnail, analyze with vision LLM (or fallback), and store."""
        capturer = self._capture_fn or _default_capture
        img = capturer()

        note_id = f"clip_{uuid.uuid4().hex[:10]}"
        thumb_bytes = _image_to_jpeg_bytes(img, max_width=640, quality=62)
        preview_bytes = _image_to_jpeg_bytes(img, max_width=420, quality=50)
        preview_b64 = base64.b64encode(preview_bytes).decode("ascii")

        self.clips_dir.mkdir(parents=True, exist_ok=True)
        thumb_path = self.clips_dir / f"{note_id}.jpg"
        thumb_path.write_bytes(thumb_bytes)

        parsed, provider_name = self._call_vision_llm(
            image_bytes=thumb_bytes,
            mode=mode,
            prompt=prompt,
            active_window=active_window,
            brain=brain,
        )

        if parsed:
            cat = str(parsed.get("category") or "").strip().lower()
            if cat not in VALID_CATEGORIES:
                cat = _detect_category(str(parsed.get("extracted_text") or ""), mode=mode)
            title = str(parsed.get("title") or "").strip() or (
                f"Screen Clip · {active_window[:40]}" if active_window else "Screen Clip"
            )
            extracted = str(parsed.get("extracted_text") or "").strip()
            summary = str(parsed.get("summary") or "").strip() or title
            explanation = str(parsed.get("explanation") or "").strip() or summary
            flashcards = _normalize_flashcards(
                parsed.get("flashcards"),
                fallback_q=f"Key insight from '{title}'?",
                fallback_a=summary,
            )
        else:
            cat = mode if mode in VALID_CATEGORIES else _detect_category(f"{active_window} {prompt}", mode=mode)
            win_label = active_window.strip() or "Active Desktop"
            title = (
                f"Error Clip · {win_label[:38]}" if cat == "error" else f"Screen Note · {win_label[:38]}"
            )
            extracted = prompt.strip() or f"Screenshot captured from {win_label}."
            summary = (
                f"Captured screen snapshot from {win_label}. "
                "Configure Gemini API or a vision-capable Ollama model for automatic OCR and explanation."
            )
            explanation = (
                "Offline screen clip saved with thumbnail preview. Paste an error traceback or connect "
                "Gemini/Ollama vision to extract verbatim code, root-cause fixes, and richer flashcards."
            )
            flashcards = [
                {
                    "q": f"What was captured in '{title}'?",
                    "a": summary,
                }
            ]

        note: dict[str, Any] = {
            "id": note_id,
            "title": title,
            "category": cat,
            "source": "screen",
            "mode": mode,
            "active_window": active_window,
            "extracted_text": extracted,
            "summary": summary,
            "explanation": explanation,
            "flashcards": flashcards,
            "pinned": False,
            "provider": provider_name,
            "thumbnail_path": str(thumb_path),
            "preview_data_url": f"data:image/jpeg;base64,{preview_b64}",
            "created_at": _utc_now_iso(),
        }

        with self._lock:
            self._notes.insert(0, note)
            self._save()
        return dict(note)

    def clip_text(
        self,
        title: str,
        raw_text: str,
        category: str = "notes",
        brain: Any | None = None,
    ) -> dict[str, Any]:
        """Clip pasted error tracebacks, code snippets, or lecture notes into the vault."""
        body = (raw_text or "").strip()
        if not body:
            raise ValueError("Clip text cannot be empty.")

        note_id = f"clip_{uuid.uuid4().hex[:10]}"
        parsed, provider_name = self._call_text_llm(title=title, raw_text=body, category=category, brain=brain)
        if parsed:
            cat = str(parsed.get("category") or "").strip().lower()
            if cat not in VALID_CATEGORIES:
                cat = _detect_category(body, mode=category)
            note_title = str(parsed.get("title") or title or "").strip() or body.splitlines()[0][:64]
            summary = str(parsed.get("summary") or "").strip() or body[:180]
            explanation = str(parsed.get("explanation") or "").strip() or summary
            flashcards = _normalize_flashcards(
                parsed.get("flashcards"),
                fallback_q=f"Key takeaway from '{note_title[:60]}'?",
                fallback_a=summary,
            )
            data = {
                "title": note_title,
                "category": cat,
                "extracted_text": body,
                "summary": summary,
                "explanation": explanation,
                "flashcards": flashcards,
                "provider": provider_name,
            }
        else:
            data = _build_offline_text_note(title=title, raw_text=body, category=category)

        note: dict[str, Any] = {
            "id": note_id,
            "source": "text",
            "mode": category,
            "active_window": "",
            "pinned": False,
            "thumbnail_path": "",
            "preview_data_url": "",
            "created_at": _utc_now_iso(),
            **data,
        }

        with self._lock:
            self._notes.insert(0, note)
            self._save()
        return dict(note)

    def list_notes(self, category: str = "all", search: str = "") -> list[dict[str, Any]]:
        cat_filter = (category or "all").strip().lower()
        q = (search or "").strip().lower()
        with self._lock:
            items = list(self._notes)

        filtered: list[dict[str, Any]] = []
        for item in items:
            if cat_filter not in ("", "all") and str(item.get("category") or "").lower() != cat_filter:
                continue
            if q:
                haystack = " ".join(
                    [
                        str(item.get("title") or ""),
                        str(item.get("extracted_text") or ""),
                        str(item.get("summary") or ""),
                        str(item.get("explanation") or ""),
                        str(item.get("category") or ""),
                    ]
                ).lower()
                if q not in haystack:
                    continue
            filtered.append(dict(item))

        filtered.sort(key=lambda n: (not bool(n.get("pinned")), str(n.get("created_at") or "")), reverse=False)
        # Keep pinned first, newest first inside each group
        pinned = [n for n in filtered if n.get("pinned")]
        unpinned = [n for n in filtered if not n.get("pinned")]
        pinned.sort(key=lambda n: str(n.get("created_at") or ""), reverse=True)
        unpinned.sort(key=lambda n: str(n.get("created_at") or ""), reverse=True)
        return pinned + unpinned

    def get_note(self, note_id: str) -> dict[str, Any] | None:
        with self._lock:
            for item in self._notes:
                if item.get("id") == note_id:
                    return dict(item)
        return None

    def toggle_pin(self, note_id: str) -> dict[str, Any] | None:
        with self._lock:
            for item in self._notes:
                if item.get("id") == note_id:
                    item["pinned"] = not bool(item.get("pinned"))
                    self._save()
                    return dict(item)
        return None

    def delete_note(self, note_id: str) -> bool:
        thumb_to_remove: Path | None = None
        with self._lock:
            idx = next((i for i, n in enumerate(self._notes) if n.get("id") == note_id), -1)
            if idx == -1:
                return False
            removed = self._notes.pop(idx)
            thumb_str = str(removed.get("thumbnail_path") or "").strip()
            if thumb_str:
                thumb_to_remove = Path(thumb_str)
            self._save()
        if thumb_to_remove is not None and thumb_to_remove.exists():
            try:
                thumb_to_remove.unlink()
            except Exception:
                pass
        return True

    def get_summary(self) -> dict[str, Any]:
        with self._lock:
            notes = list(self._notes)
        by_cat: dict[str, int] = {c: 0 for c in VALID_CATEGORIES}
        total_flashcards = 0
        pinned_count = 0
        for n in notes:
            cat = str(n.get("category") or "notes").lower()
            if cat in by_cat:
                by_cat[cat] += 1
            else:
                by_cat["notes"] += 1
            cards = n.get("flashcards")
            if isinstance(cards, list):
                total_flashcards += len(cards)
            if n.get("pinned"):
                pinned_count += 1
        return {
            "total": len(notes),
            "pinned": pinned_count,
            "flashcards": total_flashcards,
            "categories": by_cat,
        }
