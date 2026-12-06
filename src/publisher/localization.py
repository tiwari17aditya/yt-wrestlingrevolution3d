"""Multi-language metadata and subtitle localization engine for YouTube.

Enables global audience reach by translating titles, descriptions, and gameplay cues
into primary non-English player demographics for Wrestling Revolution:
- Russian (ru): Eastern European wrestling & mobile gaming audience
- Portuguese (pt): Brazil & Latin American mobile gaming audience
- Spanish (es): Latin America & European Spanish-speaking community
- German (de): European pro wrestling gaming audience
- French (fr): French mobile gaming audience

Features:
- YouTube Data API v3 'localizations' payload formatting.
- AI-powered localization via Google GenAI / Gemini when configured.
- High-fidelity offline deterministic dictionary & template fallback.
- Character boundary validation (YouTube title <= 100 chars, description <= 5000 chars).
"""

import re
from pathlib import Path
from typing import Dict, List, Optional, Any
from src.logging_config import get_logger

logger = get_logger(component="MetadataLocalizer")


# High-frequency community gaming vocabulary mapping for Wrestling Revolution
GAME_VOCABULARY = {
    "ru": {
        "Wrestling Revolution": "Wrestling Revolution",
        "Wrestling": "Рестлинг",
        "Episode": "Эпизод",
        "Ep": "Эп.",
        "Championship": "Чемпионство",
        "Title Match": "Титульный матч",
        "Steel Cage": "Стальная клетка",
        "Finisher": "Финишер",
        "Main Event": "Мэйн-ивент",
        "Backstage": "За кулисами",
        "Steel Chair": "Стальной стул",
        "Pinfall": "Удержание",
        "Submission": "Болевой приём",
        "Career Mode": "Режим карьеры",
        "Top Rope": "Верхний канат",
        "Battle Royal": "Королевская битва",
        "Guide": "Гайд",
        "Tips": "Советы",
    },
    "pt": {
        "Wrestling Revolution": "Wrestling Revolution",
        "Wrestling": "Luta Livre",
        "Episode": "Episódio",
        "Ep": "Ep.",
        "Championship": "Campeonato",
        "Title Match": "Luta pelo Título",
        "Steel Cage": "Jaula de Aço",
        "Finisher": "Finalizador",
        "Main Event": "Evento Principal",
        "Backstage": "Bastidores",
        "Steel Chair": "Cadeira de Aço",
        "Pinfall": "Pinfall",
        "Submission": "Submissão",
        "Career Mode": "Modo Carreira",
        "Top Rope": "Corda Superior",
        "Battle Royal": "Battle Royal",
        "Guide": "Guia Completo",
        "Tips": "Dicas",
    },
    "es": {
        "Wrestling Revolution": "Wrestling Revolution",
        "Wrestling": "Lucha Libre",
        "Episode": "Episodio",
        "Ep": "Ep.",
        "Championship": "Campeonato",
        "Title Match": "Lucha Titular",
        "Steel Cage": "Jaula de Acero",
        "Finisher": "Remate Final",
        "Main Event": "Evento Estelar",
        "Backstage": "Bastidores",
        "Steel Chair": "Silla de Acero",
        "Pinfall": "Conteo",
        "Submission": "Rendición",
        "Career Mode": "Modo Carrera",
        "Top Rope": "Tercera Cuerda",
        "Battle Royal": "Batalla Real",
        "Guide": "Guía",
        "Tips": "Consejos",
    },
    "de": {
        "Wrestling Revolution": "Wrestling Revolution",
        "Wrestling": "Wrestling",
        "Episode": "Folge",
        "Ep": "Folge",
        "Championship": "Meisterschaft",
        "Title Match": "Titelmatch",
        "Steel Cage": "Stahlkäfig",
        "Finisher": "Finisher",
        "Main Event": "Hauptkampf",
        "Backstage": "Backstage",
        "Steel Chair": "Stahlstuhl",
        "Pinfall": "Pinfall",
        "Submission": "Aufgabegriff",
        "Career Mode": "Karrieremodus",
        "Top Rope": "Top Rope",
        "Battle Royal": "Battle Royal",
        "Guide": "Guide & Tipps",
        "Tips": "Tipps",
    },
    "fr": {
        "Wrestling Revolution": "Wrestling Revolution",
        "Wrestling": "Catch",
        "Episode": "Épisode",
        "Ep": "Ép.",
        "Championship": "Championnat",
        "Title Match": "Match pour le Titre",
        "Steel Cage": "Cage d'Acier",
        "Finisher": "Prise de Finition",
        "Main Event": "Combat Principal",
        "Backstage": "Coulisses",
        "Steel Chair": "Chaise en Acier",
        "Pinfall": "Tombé",
        "Submission": "Soumission",
        "Career Mode": "Mode Carrière",
        "Top Rope": "Troisième Corde",
        "Battle Royal": "Bataille Royale",
        "Guide": "Guide complet",
        "Tips": "Astuces",
    },
}

LOCALIZED_DESCRIPTIONS = {
    "ru": {
        "greeting": "Добро пожаловать в Wrestling Revolution! В выпуске #{episode} мы продолжаем путь к чемпионскому поясу.",
        "body": "В этом видео: зрелищные броски, хардкорные приёмы, переговоры по контракту и главный бой вечера.",
        "cta": "Понравился матч? Поставьте лайк 👍 и подпишитесь на канал 🔔, чтобы не пропустить новые выпуски!",
        "playlist": "📺 Плейлист всех выпусков Wrestling Revolution:",
    },
    "pt": {
        "greeting": "Bem-vindos ao Wrestling Revolution! No episódio #{episode}, seguimos na busca pelo cinturão mundial.",
        "body": "Neste episódio: combates intensos no ringue, golpes do topo das cordas, lutas hardcore e Modo Carreira.",
        "cta": "Gostou do episódio? Deixe seu like 👍 e inscreva-se no canal 🔔 para acompanhar todas as lutas!",
        "playlist": "📺 Playlist oficial completa da série:",
    },
    "es": {
        "greeting": "¡Bienvenidos a Wrestling Revolution! En el episodio #{episode}, seguimos luchando por el campeonato mundial.",
        "body": "En este video: combates intensos, llaves de rendición, acción extrema con sillas y modo carrera.",
        "cta": "¿Te gustó el combate? ¡Deja tu like 👍 y suscríbete al canal 🔔 para no perderte nuevos episodios!",
        "playlist": "📺 Lista de reproducción oficial de la serie:",
    },
    "de": {
        "greeting": "Willkommen bei Wrestling Revolution! In Folge #{episode} kämpfen wir uns weiter Richtung Titelgold.",
        "body": "In dieser Episode: harte Wrestling-Action, Top-Rope-Finisher, Backstage-Konfrontationen und Karrieremodus.",
        "cta": "Hat dir das Match gefallen? Hinterlasse einen Daumen hoch 👍 und abonniere den Kanal 🔔!",
        "playlist": "📺 Komplette Playlist zur Serie:",
    },
    "fr": {
        "greeting": "Bienvenue sur Wrestling Revolution ! Dans l'épisode #{episode}, nous poursuivons notre conquête du titre.",
        "body": "Au programme : combats intenses sur le ring, prises de finition, chaos hardcore et mode carrière.",
        "cta": "Si ce match vous a plu, laissez un pouce bleu 👍 et abonnez-vous 🔔 pour ne rien manquer !",
        "playlist": "📺 Playlist officielle de la série :",
    },
}


class MetadataLocalizer:
    """Generates localized titles and descriptions for YouTube Data API v3."""

    SUPPORTED_LANGUAGES = ["ru", "pt", "es", "de", "fr"]

    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        gemini_model: str = "gemini-2.5-flash",
    ) -> None:
        self.gemini_api_key = gemini_api_key
        self.gemini_model = gemini_model

    def _is_gemini_configured(self) -> bool:
        """Checks if a valid, non-placeholder Gemini API key is available."""
        if not self.gemini_api_key:
            return False
        cleaned = self.gemini_api_key.strip()
        return bool(cleaned and cleaned != "your-gemini-api-key-here" and len(cleaned) > 10)

    def generate_localizations(
        self,
        primary_title: str,
        primary_description: str,
        episode_number: Optional[int] = None,
        playlist_url: Optional[str] = None,
        events: Optional[List[Any]] = None,
    ) -> Dict[str, Dict[str, str]]:
        """Generates localized metadata dictionaries for supported languages.
        
        Format compliant with YouTube Data API v3 'localizations':
        {
            "ru": {"title": "...", "description": "..."},
            "pt": {"title": "...", "description": "..."},
            "es": {"title": "...", "description": "..."}
        }
        """
        localizations: Dict[str, Dict[str, str]] = {}

        # Attempt AI generation if configured
        if self._is_gemini_configured():
            try:
                ai_localizations = self._generate_gemini_localizations(
                    primary_title=primary_title,
                    episode_number=episode_number,
                    playlist_url=playlist_url,
                )
                if ai_localizations:
                    logger.info(
                        "Generated YouTube localizations via Gemini AI",
                        extra_data={"languages": list(ai_localizations.keys())},
                    )
                    return ai_localizations
            except Exception as e:
                logger.warning(
                    f"Gemini AI localization failed ({e}); falling back to deterministic community engine."
                )

        # Deterministic community dictionary fallback
        for lang in self.SUPPORTED_LANGUAGES:
            loc_title = self._translate_title_rule_based(primary_title, lang, episode_number)
            loc_desc = self._generate_description_rule_based(
                primary_description=primary_description,
                lang=lang,
                episode_number=episode_number,
                playlist_url=playlist_url,
            )
            localizations[lang] = {
                "title": loc_title[:100],
                "description": loc_desc[:5000],
            }

        logger.info(
            "Synthesized deterministic YouTube metadata localizations",
            extra_data={"languages": list(localizations.keys())},
        )
        return localizations

    def _translate_title_rule_based(
        self,
        title: str,
        lang: str,
        episode_number: Optional[int] = None,
    ) -> str:
        """Translates an English YouTube title using domain vocabulary and regex substitution."""
        translated = title
        vocab = GAME_VOCABULARY.get(lang, {})

        # Replace episode prefix if present
        if episode_number:
            ep_patterns = [
                (r"#\s*(\d+)", f"#{episode_number}"),
                (r"Episode\s*#?\s*(\d+)", f"{vocab.get('Episode', 'Episode')} #{episode_number}"),
                (r"Ep\.\s*(\d+)", f"{vocab.get('Ep', 'Ep.')} {episode_number}"),
            ]
            for pat, repl in ep_patterns:
                translated = re.sub(pat, repl, translated, flags=re.IGNORECASE)

        # Replace known game phrases
        for en_term, target_term in vocab.items():
            pattern = re.compile(rf"\b{re.escape(en_term)}\b", re.IGNORECASE)
            translated = pattern.sub(target_term, translated)

        # Enforce max title length of 100 characters
        if len(translated) > 100:
            translated = translated[:97] + "..."

        return translated

    def _generate_description_rule_based(
        self,
        primary_description: str,
        lang: str,
        episode_number: Optional[int] = None,
        playlist_url: Optional[str] = None,
    ) -> str:
        """Constructs an engaging localized video description."""
        templates = LOCALIZED_DESCRIPTIONS.get(lang, LOCALIZED_DESCRIPTIONS["ru"])
        ep_val = episode_number or 1

        greeting = templates["greeting"].format(episode=ep_val)
        body = templates["body"]
        cta = templates["cta"]

        lines = [
            greeting,
            "",
            body,
            "",
            cta,
        ]

        if playlist_url:
            lines.extend([
                "",
                f"{templates['playlist']} {playlist_url}",
            ])

        # Extract and append timestamps/chapters from original description if present
        timestamps = self._extract_timestamps(primary_description)
        if timestamps:
            header_map = {
                "ru": "⏱️ ТАЙМКОДЫ И ГЛАВЫ:",
                "pt": "⏱️ CAPÍTULOS E TIMESTAMPS:",
                "es": "⏱️ CAPÍTULOS Y MARCAS DE TIEMPO:",
                "de": "⏱️ KAPITEL & ZEITSTEMPEL:",
                "fr": "⏱️ CHAPITRES & HORODATAGES:",
            }
            lines.extend([
                "",
                "────────────────────────────────────────",
                header_map.get(lang, "⏱️ CHAPTERS & TIMESTAMPS:"),
                *timestamps,
            ])

        return "\n".join(lines)

    def _extract_timestamps(self, text: str) -> List[str]:
        """Extracts valid YouTube timestamp lines (e.g., '00:00 - ...') from text."""
        timestamp_lines = []
        for line in text.splitlines():
            stripped = line.strip()
            # Match 00:00 or 0:00 patterns at line start
            if re.match(r"^\d{1,2}:\d{2}\s*[-–—]", stripped):
                timestamp_lines.append(stripped)
        return timestamp_lines

    def _generate_gemini_localizations(
        self,
        primary_title: str,
        episode_number: Optional[int] = None,
        playlist_url: Optional[str] = None,
    ) -> Optional[Dict[str, Dict[str, str]]]:
        """Uses Google GenAI / Gemini to produce natural localizations."""
        try:
            from google import genai
            import json

            client = genai.Client(api_key=self.gemini_api_key)
            prompt = (
                f"You are a YouTube Gaming localization expert for 'Wrestling Revolution'.\n"
                f"Primary English Title: {primary_title}\n"
                f"Episode Number: {episode_number}\n\n"
                f"Translate and localize the video title and description into 5 key global languages:\n"
                f"1. German ('de') - European wrestling gaming community\n"
                f"2. Spanish ('es') - Latin American & European Spanish lucha libre / wrestling audience\n"
                f"3. Russian ('ru') - Eastern European gaming audience\n"
                f"4. French ('fr') - French mobile gaming audience\n"
                f"5. Portuguese ('pt') - Brazilian mobile gaming community\n\n"
                f"Rules:\n"
                f"- Title MUST be <= 100 characters in each language.\n"
                f"- Description should be 2-3 engaging paragraphs with a Call-To-Action (Like & Subscribe).\n"
                f"- Return strict JSON with format:\n"
                f"{{\n"
                f'  "de": {{"title": "...", "description": "..."}},\n'
                f'  "es": {{"title": "...", "description": "..."}},\n'
                f'  "ru": {{"title": "...", "description": "..."}},\n'
                f'  "fr": {{"title": "...", "description": "..."}},\n'
                f'  "pt": {{"title": "...", "description": "..."}}\n'
                f"}}\n"
                f"Return ONLY JSON."
            )

            response = client.models.generate_content(
                model=self.gemini_model,
                contents=prompt,
            )
            raw_text = response.text.strip()
            if raw_text.startswith("```"):
                raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
                raw_text = re.sub(r"\s*```$", "", raw_text)

            parsed = json.loads(raw_text)
            validated = {}
            for lang in self.SUPPORTED_LANGUAGES:
                if lang in parsed and "title" in parsed[lang] and "description" in parsed[lang]:
                    validated[lang] = {
                        "title": parsed[lang]["title"][:100],
                        "description": parsed[lang]["description"][:5000],
                    }
            return validated if len(validated) >= 3 else None
        except Exception as e:
            logger.warning(f"Error calling Gemini for localization: {e}")
            return None

    def localize_text(self, text: str, lang: str) -> str:
        """Translates arbitrary gaming caption/event text into target language."""
        if lang == "en":
            return text
        vocab = GAME_VOCABULARY.get(lang, {})
        translated = text
        for en_term, target_term in vocab.items():
            pattern = re.compile(rf"\b{re.escape(en_term)}\b", re.IGNORECASE)
            translated = pattern.sub(target_term, translated)
        return translated

    def generate_srt_captions(
        self,
        events: List[Any],
        lang: str,
        output_path: Path,
        default_duration: float = 3.5,
    ) -> Path:
        """Generates a standard SubRip (.srt) subtitle file for YouTube closed captions."""
        output_path.parent.mkdir(parents=True, exist_ok=True)

        def format_srt_time(seconds: float) -> str:
            hrs = int(seconds // 3600)
            mins = int((seconds % 3600) // 60)
            secs = int(seconds % 60)
            millis = int(round((seconds - int(seconds)) * 1000))
            return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"

        srt_blocks = []
        for idx, ev in enumerate(events, start=1):
            st = float(getattr(ev, "start_time", 0.0))
            et = float(getattr(ev, "end_time", st + default_duration))
            if et <= st:
                et = st + default_duration
            if et - st < 2.5:
                et = st + 2.5

            raw_desc = getattr(ev, "description", "").strip()
            clean_desc = re.sub(r"^[^\w\s]+", "", raw_desc).strip()
            localized_desc = self.localize_text(clean_desc, lang)

            srt_blocks.append(
                f"{idx}\n"
                f"{format_srt_time(st)} --> {format_srt_time(et)}\n"
                f"{localized_desc}\n"
            )

        output_path.write_text("\n".join(srt_blocks), encoding="utf-8")
        logger.info(f"Generated {lang.upper()} .srt closed caption file with {len(events)} cues at {output_path}")
        return output_path
