"""Pre-generate studio-mastered intro voice audio files for zero-latency, zero-risk cloud execution."""
import asyncio
import subprocess
from pathlib import Path
import edge_tts

INTRO_DIR = Path("assets/audio/intros")
INTRO_DIR.mkdir(parents=True, exist_ok=True)

VOICE = "en-IN-PrabhatNeural"
RATE = "+2%"
PITCH = "+0Hz"

INTRO_SCRIPTS = [
    {
        "filename": "intro_hinglish_variant_1.mp3",
        "voice": VOICE,
        "rate": "+2%",
        "pitch": "+0Hz",
        "text": (
            "Yo wrestling fans! Welcome back to Wrestling Revolution. "
            "Aaj hum ring me utrenge aur ek dhamakedar championship match ladenge. "
            "Let's get right into the action!"
        )
    },
    {
        "filename": "intro_hinglish_variant_2.mp3",
        "voice": VOICE,
        "rate": "+2%",
        "pitch": "+0Hz",
        "text": (
            "Hey what is up wrestling fans! Welcome to Wrestling Revolution. "
            "Aaj ke main event me hum top rope finishers aur hardcore chaos dekhenge. Let's roll!"
        )
    },
    {
        "filename": "intro_hinglish_variant_3.mp3",
        "voice": VOICE,
        "rate": "+2%",
        "pitch": "+0Hz",
        "text": (
            "Welcome back wrestling fans to Wrestling Revolution! "
            "Aaj ka episode full intense hone wala hai. Ready ho jao main event ke liye. Let's do this!"
        )
    },
    {
        "filename": "intro_english_variant_1.mp3",
        "voice": "en-US-BrianMultilingualNeural",
        "rate": "+0%",
        "pitch": "+0Hz",
        "text": (
            "Yo wrestling fans! Welcome back to Wrestling Revolution. "
            "Today we're stepping into the squared circle for a huge main event showdown. Let's ring the bell!"
        )
    },
    {
        "filename": "intro_english_variant_2.mp3",
        "voice": "en-US-AndrewMultilingualNeural",
        "rate": "+0%",
        "pitch": "+0Hz",
        "text": (
            "Hey what's up wrestling fans! Welcome back to another episode "
            "of Wrestling Revolution. Let's chase that championship gold!"
        )
    }
]


async def generate_and_master(item):
    temp_file = INTRO_DIR / f"temp_{item['filename']}"
    target_file = INTRO_DIR / item["filename"]

    rate = item.get("rate", RATE)
    pitch = item.get("pitch", PITCH)

    # Synthesize
    comm = edge_tts.Communicate(item["text"], voice=item["voice"], rate=rate, pitch=pitch)
    await comm.save(str(temp_file))

    # Master to broadcast standard -17.0 LUFS with natural human vocal warmth & crispness
    af = (
        "highpass=f=85,lowpass=f=13500,"
        "equalizer=f=190:t=q:w=1.1:g=1.5,"
        "equalizer=f=4500:t=q:w=1.2:g=1.2,"
        "loudnorm=I=-17.0:TP=-1.0:LRA=5.0"
    )
    cmd = [
        "ffmpeg", "-y", "-i", str(temp_file),
        "-af", af,
        "-c:a", "libmp3lame", "-b:a", "192k",
        str(target_file)
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    temp_file.unlink(missing_ok=True)
    print(f"Mastered intro: {target_file.name} ({target_file.stat().st_size} bytes)")


async def main():
    print(f"Generating {len(INTRO_SCRIPTS)} pre-baked intro audio files in {INTRO_DIR}...")
    tasks = [generate_and_master(item) for item in INTRO_SCRIPTS]
    await asyncio.gather(*tasks)
    print("All pre-baked intros successfully generated and mastered to -17 LUFS!")


if __name__ == "__main__":
    asyncio.run(main())
