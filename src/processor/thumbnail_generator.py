"""Automated high-CTR thumbnail generation from video gameplay keyframes."""

import subprocess
from pathlib import Path
from typing import Optional, List, Any
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from src.logging_config import get_logger
from src.exceptions import VideoProcessingError

logger = get_logger(component="ThumbnailGenerator")


class ThumbnailGenerator:
    """Extracts high-impact gameplay frames, enhances colors, and adds clean branding badges."""

    def __init__(self, output_dir: Path = Path("output")) -> None:
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def select_best_timestamp(self, events: Optional[List[Any]] = None, duration: float = 180.0) -> float:
        """Picks optimal timestamp featuring prominent gameplay action rather than loading screens or menus."""
        if events:
            # Look for peak in-ring action events once match starts (>= 25.0s)
            action_keywords = ["finisher", "title", "championship", "cage", "chair", "table", "suplex", "brawl", "pinfall", "diving"]
            for ev in events:
                desc = getattr(ev, "description", "").lower()
                st = getattr(ev, "start_time", 0.0)
                if any(kw in desc for kw in action_keywords) and st >= 25.0:
                    if st < 30.0:
                        return min(float(st + 10.0), 45.0)
                    return float(st + 5.0)

            # Fallback to any action event > 15.0s
            for ev in events:
                desc = getattr(ev, "description", "").lower()
                st = getattr(ev, "start_time", 0.0)
                if any(kw in desc for kw in action_keywords) and st > 15.0:
                    return float(st + 5.0)

            # Fallback to second event if first is menu/entrance
            if len(events) > 1:
                return float(getattr(events[1], "start_time", 15.0) + 5.0)

        # Default to 25% of video duration (avoiding intro screen)
        if duration > 40.0:
            return min(duration * 0.25, 45.0)
        return max(5.0, duration * 0.2)

    def extract_enhanced_frame(
        self,
        video_path: Path,
        output_frame_path: Path,
        timestamp: float,
    ) -> Path:
        """Extracts 16:9 frame, crops out mobile HUD buttons, and applies cinematic color grading."""
        output_frame_path.parent.mkdir(parents=True, exist_ok=True)

        # 1. Crop to 16:9 centered (cuts extra ultrawide phone edges)
        # 2. Crop center-top 64% (crop=iw*0.64:ih*0.64:(iw-iw*0.64)/2:(ih-ih*0.64)*0.38)
        #    to eliminate top HUD health bars and bottom mobile joystick / A-G-R-P buttons
        # 3. Scale to YouTube standard 1280x720
        # 4. Color grade: +20% contrast, +30% saturation, unsharp filter for 1 clear focal point
        vf = (
            "crop=min(iw\\,ih*16/9):min(ih\\,iw*9/16),"
            "crop=iw*0.64:ih*0.64:(iw-iw*0.64)/2:(ih-ih*0.64)*0.38,"
            "scale=1280:720,"
            "eq=contrast=1.20:brightness=0.03:saturation=1.30,"
            "unsharp=5:5:1.0:5:5:0.0"
        )

        cmd = [
            "ffmpeg",
            "-y",
            "-ss", str(max(0.0, timestamp)),
            "-i", str(video_path),
            "-vf", vf,
            "-vframes", "1",
            "-q:v", "2",
            str(output_frame_path),
        ]

        logger.info(f"Extracting enhanced 16:9 thumbnail at {timestamp:.2f}s from {video_path.name}")
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            if not output_frame_path.exists():
                raise VideoProcessingError(
                    operation="extract_enhanced_frame",
                    root_cause=f"FFmpeg exited without writing thumbnail: {res.stderr}",
                    recovery_action="Check FFmpeg installation and video format.",
                    file_path=str(video_path),
                )
            return output_frame_path
        except subprocess.CalledProcessError as e:
            logger.error(f"FFmpeg thumbnail extraction failed: {e.stderr}")
            raise VideoProcessingError(
                operation="extract_enhanced_frame",
                root_cause=e.stderr or str(e),
                recovery_action="Ensure video has valid video stream and FFmpeg is in PATH.",
                file_path=str(video_path),
            )

    def _apply_cinematic_vignette(self, img: Image.Image) -> Image.Image:
        """Applies a smooth edge vignette to focus attention onto the gameplay action."""
        import numpy as np
        w, h = img.size
        mask = np.zeros((h, w), dtype=np.float32)
        cx, cy = w / 2.0, h / 2.0
        max_rx, max_ry = w / 1.6, h / 1.6

        y_indices, x_indices = np.indices((h, w))
        dist = np.sqrt(((x_indices - cx) / max_rx) ** 2 + ((y_indices - cy) / max_ry) ** 2)

        vignette_threshold = 0.55
        ramp = np.clip((dist - vignette_threshold) / (1.0 - vignette_threshold), 0.0, 1.0)
        mask = ramp * 175.0  # Max shadow alpha

        vig_arr = np.zeros((h, w, 4), dtype=np.uint8)
        vig_arr[..., 3] = mask.astype(np.uint8)
        vig_img = Image.fromarray(vig_arr, mode="RGBA")

        return Image.alpha_composite(img.convert("RGBA"), vig_img)

    def apply_badge_overlay(
        self,
        image_path: Path,
        badge_text: str,
        series_tag: str = "WRESTLING REVOLUTION",
        hook_text: Optional[str] = None,
    ) -> Path:
        """Draws a premium studio gamer plate with series branding, episode pill, and hook."""
        try:
            with Image.open(image_path) as raw_img:
                img = self._apply_cinematic_vignette(raw_img)
                width, height = img.size

                overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                draw = ImageDraw.Draw(overlay)

                # Load fonts with high-impact fallbacks
                def load_font(names: List[str], size: int) -> ImageFont.ImageFont:
                    bundled_dirs = [
                        Path("config/fonts"),
                        Path(__file__).resolve().parent.parent.parent / "config" / "fonts",
                        Path("assets/fonts"),
                    ]
                    extended_names = list(names)
                    for linux_alt in [
                        "DejaVuSans-Bold.ttf",
                        "LiberationSans-Bold.ttf",
                        "FreeSansBold.ttf",
                        "DejaVuSans.ttf",
                    ]:
                        if linux_alt not in extended_names:
                            extended_names.append(linux_alt)

                    for bdir in bundled_dirs:
                        if bdir.exists():
                            for name in extended_names:
                                fpath = bdir / name
                                if fpath.exists():
                                    try:
                                        return ImageFont.truetype(str(fpath), size)
                                    except Exception:
                                        pass

                    sys_dirs = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts"), Path("/usr/local/share/fonts")]
                    for sdir in sys_dirs:
                        if sdir.exists():
                            for name in extended_names:
                                fpath = sdir / name
                                if fpath.exists():
                                    try:
                                        return ImageFont.truetype(str(fpath), size)
                                    except Exception:
                                        pass
                                try:
                                    matches = list(sdir.rglob(name))
                                    if matches:
                                        return ImageFont.truetype(str(matches[0]), size)
                                except Exception:
                                    pass
                    return ImageFont.load_default()


                font_brand = load_font(["segoeuib.ttf", "arialbd.ttf"], int(height * 0.030))
                font_ep = load_font(["impact.ttf", "arialbd.ttf"], int(height * 0.052))
                font_hook = load_font(["impact.ttf", "arialbd.ttf"], int(height * 0.072))

                px, py = int(width * 0.035), int(height * 0.06)
                brand_str = series_tag.upper()
                ep_str = badge_text.upper()
                hook_str = (hook_text or "").upper().strip()

                b_box = draw.textbbox((0, 0), brand_str, font=font_brand)
                e_box = draw.textbbox((0, 0), ep_str, font=font_ep)
                h_box = draw.textbbox((0, 0), hook_str, font=font_hook) if hook_str else (0, 0, 0, 0)

                brand_w = b_box[2] - b_box[0]
                ep_w = e_box[2] - e_box[0]
                hook_w = h_box[2] - h_box[0]

                plate_w = max(brand_w, ep_w + 30, hook_w) + 48
                plate_h = int(height * 0.23) if hook_str else int(height * 0.15)

                # Dark glassmorphic plate with gold border
                draw.rounded_rectangle(
                    [px, py, px + plate_w, py + plate_h],
                    radius=14,
                    fill=(12, 15, 20, 235),
                    outline=(255, 179, 0, 230),
                    width=3,
                )

                # Series brand tag (amber/gold)
                draw.text((px + 22, py + 14), brand_str, font=font_brand, fill=(255, 193, 7, 255))

                # Episode pill (Flame orange)
                ep_pill_w = ep_w + 22
                pill_y = py + int(height * 0.058)
                pill_h = int(height * 0.065)
                draw.rounded_rectangle(
                    [px + 20, pill_y, px + 20 + ep_pill_w, pill_y + pill_h],
                    radius=6,
                    fill=(230, 81, 0, 255),
                )
                draw.text((px + 30, pill_y + int(pill_h * 0.08)), ep_str, font=font_ep, fill=(255, 255, 255, 255))

                # Dynamic Action Hook (Crisp white with shadow)
                if hook_str:
                    hook_y = pill_y + pill_h + int(height * 0.015)
                    # Shadow
                    draw.text((px + 24, hook_y + 2), hook_str, font=font_hook, fill=(0, 0, 0, 200))
                    # Foreground
                    draw.text((px + 22, hook_y), hook_str, font=font_hook, fill=(255, 255, 255, 255))

                final_img = Image.alpha_composite(img, overlay).convert("RGB")
                final_img.save(image_path, "JPEG", quality=95)
                logger.info(f"Rendered studio thumbnail badge into {image_path.name}")
                return image_path

        except Exception as e:
            logger.warning(f"Could not apply badge overlay to thumbnail: {e}")
            return image_path

    def generate_complementary_badge_text(
        self,
        events: Optional[List[Any]] = None,
        title: Optional[str] = None,
        episode_number: Optional[int] = None,
    ) -> str:
        """Synthesizes exactly 2 to 3 high-contrast words complementing the title for Suggested Videos."""
        event_str = " ".join([getattr(ev, "description", "") for ev in (events or [])]).lower()
        title_str = (title or "").lower()
        combined = f"{event_str} {title_str}"

        # 1. High-stakes Championship & Stipulation Matches
        if any(k in combined for k in ["championship", "title", "belt"]):
            return "TITLE MATCH!"
        if any(k in combined for k in ["cage", "hell", "elimination"]):
            return "STEEL CAGE!"
        if any(k in combined for k in ["battle royal", "royal", "rumble"]):
            return "ALL-OUT WAR!"

        # 2. Hardcore & High-Impact Spots
        if any(k in combined for k in ["table", "ladder", "chair", "hardcore", "weapon"]):
            return "BRUTAL SPOT!"
        if any(k in combined for k in ["top rope", "diving", "splash", "moonsault"]):
            return "TOP ROPE!"
        if any(k in combined for k in ["knockout", "ko", "referee stoppage", "blood"]):
            return "BRUTAL KO!"
        if any(k in combined for k in ["finisher", "submission", "pinfall", "three-count"]):
            return "MAIN EVENT!"

        # 3. Backstage, Career & Training
        if any(k in combined for k in ["backstage", "locker", "ambush", "brawl"]):
            return "BACKSTAGE WAR!"
        if any(k in combined for k in ["contract", "negotiation", "booking", "roster"]):
            return "BIG DEAL?!"
        if any(k in combined for k in ["promo", "entrance", "taunt"]):
            return "RIVALRY SPARKS!"
        if any(k in combined for k in ["gym", "training", "stat"]):
            return "MAX STATS!"

        # 4. Default High-CTR Fallbacks
        fallbacks = ["MAIN EVENT!", "MUST WATCH!", "TITLE SHOT!", "BRUTAL KO!"]
        ep_idx = (episode_number or 1) % len(fallbacks)
        return fallbacks[ep_idx]

    def select_template(
        self,
        events: Optional[List[Any]] = None,
        episode_number: Optional[int] = None,
        template_dirs: Optional[List[Path]] = None,
    ) -> Optional[Path]:
        """Selects a non-repeating 16:9 cover template based on event theme and episode index."""
        dirs = template_dirs or [
            Path("data/thumbnails/templates"),
            Path("assets/thumbnails/templates"),
            Path(__file__).resolve().parent.parent.parent / "data" / "thumbnails" / "templates",
        ]
        event_text = " ".join([getattr(ev, "description", "") for ev in (events or [])]).lower()
        ep_idx = max(0, (episode_number or 1) - 1)

        scenario_pools = [
            (["championship", "title", "belt"], ["championship_template.jpg", "ring_gold_rush.jpg", "title_spotlight.jpg", "ppv_stadium.jpg"]),
            (["cage", "steel"], ["cage_template.jpg", "ring_steel_cyan.jpg", "underground_ring.jpg"]),
            (["chair", "table", "ladder", "hardcore", "weapon"], ["hardcore_template.jpg", "ring_crimson_ppv.jpg", "ringside_brawl.jpg", "underground_ring.jpg"]),
            (["backstage", "locker", "brawl", "ambush"], ["backstage_template.jpg", "ringside_brawl.jpg", "underground_ring.jpg"]),
            (["entrance", "promo", "career", "contract"], ["arena_template.jpg", "lucha_main_event.jpg", "ppv_stadium.jpg", "title_spotlight.jpg"]),
        ]

        for tdir in dirs:
            if not tdir.exists():
                continue

            all_templates = sorted(p for p in tdir.glob("*.jpg") if p.is_file())
            if not all_templates:
                continue

            # Keep ring_template.jpg at index 0 so Episode #1 always anchors on reference ring cover
            ring_first = tdir / "ring_template.jpg"
            if ring_first in all_templates:
                all_templates = [ring_first] + [p for p in all_templates if p != ring_first]

            matched_pool = []
            for keywords, candidates in scenario_pools:
                if any(k in event_text for k in keywords):
                    matched_pool = [tdir / name for name in candidates if (tdir / name).exists()]
                    break

            if matched_pool:
                return matched_pool[ep_idx % len(matched_pool)]

            return all_templates[ep_idx % len(all_templates)]

        return None

    def generate_thumbnail(
        self,
        video_path: Path,
        output_path: Path,
        events: Optional[List[Any]] = None,
        duration: float = 180.0,
        episode_number: Optional[int] = None,
        badge_text: Optional[str] = None,
        branding_style: str = "grunge",
        timestamp: Optional[float] = None,
        hook_text: Optional[str] = None,
    ) -> Path:
        """Full orchestration: checks pre-generated episode art, or extracts 16:9 focus frame and applies branding."""
        import shutil

        # 1. Determine 2-3 word complementary badge text if not explicitly provided
        if not hook_text:
            hook_text = self.generate_complementary_badge_text(
                events=events,
                title=None,
                episode_number=episode_number,
            )

        # 2. Check if a high-CTR cinematic thumbnail already exists for this episode
        if episode_number is not None:
            candidate_dirs = [
                Path("data/thumbnails"),
                Path("assets/thumbnails"),
                self.output_dir / "thumbnails",
            ]
            for cdir in candidate_dirs:
                curated_file = cdir / f"episode_{episode_number:02d}.jpg"
                if curated_file.exists():
                    logger.info(f"Using curated cinematic thumbnail for Episode #{episode_number}: {curated_file}")
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(curated_file, output_path)
                    return output_path

        # 3. Check for curated thematic scenario template background & rotate across covers
        template_applied = False
        chosen_template = self.select_template(events=events, episode_number=episode_number)

        if chosen_template and chosen_template.exists():
            logger.info(f"Applying thematic scenario background template: {chosen_template.name}")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(chosen_template, output_path)
            template_applied = True
        else:
            # Fallback to extracting enhanced 16:9 focus frame from video
            ts = timestamp if timestamp is not None else self.select_best_timestamp(events=events, duration=duration)
            self.extract_enhanced_frame(video_path, output_path, ts)

        # 4. Apply branding overlay
        label = badge_text
        if not label and episode_number is not None:
            label = f"#{episode_number}"

        if branding_style == "grunge":
            try:
                from src.processor.cinematic_branding import apply_cinematic_grunge_branding
                apply_cinematic_grunge_branding(
                    image_path=output_path,
                    episode_number=episode_number,
                    badge_text=label,
                    output_path=output_path,
                    include_logo=not template_applied,
                    hook_badge_text=hook_text,
                )
                logger.info(f"Applied cinematic grunge branding to {output_path.name}")
                if episode_number is not None:
                    archive_path = Path("data/thumbnails") / f"episode_{episode_number:02d}.jpg"
                    archive_path.parent.mkdir(parents=True, exist_ok=True)
                    if output_path.resolve() != archive_path.resolve():
                        shutil.copy2(output_path, archive_path)
                        logger.info(f"Archived episode thumbnail to {archive_path}")
                return output_path
            except Exception as ge:
                logger.warning(f"Could not apply grunge branding, falling back to studio badge: {ge}")

        # Fallback to studio plate
        if not label and episode_number is not None:
            label = f"EPISODE #{episode_number:02d}"

        if label:
            self.apply_badge_overlay(output_path, badge_text=label, hook_text=hook_text)

        if episode_number is not None:
            archive_path = Path("data/thumbnails") / f"episode_{episode_number:02d}.jpg"
            archive_path.parent.mkdir(parents=True, exist_ok=True)
            if output_path.resolve() != archive_path.resolve():
                shutil.copy2(output_path, archive_path)
                logger.info(f"Archived episode thumbnail to {archive_path}")

        logger.info(f"Custom 16:9 YouTube thumbnail generated successfully at: {output_path}")
        return output_path

