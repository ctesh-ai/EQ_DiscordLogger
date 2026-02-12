"""Set the Discord bot's avatar/profile picture."""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import discord
from eq_pvp_bot.config import Config


async def set_avatar():
    """Set the bot's avatar from profile.jpg."""
    # Load config
    config_path = Path(__file__).parent.parent / "config" / "config.yaml"
    config = Config.load(config_path)

    # Path to avatar image
    avatar_path = Path(__file__).parent.parent / "profile.jpg"

    if not avatar_path.exists():
        print(f"Error: Avatar file not found at {avatar_path}")
        return False

    print(f"Loading avatar from: {avatar_path}")

    # Read the image
    with open(avatar_path, "rb") as f:
        avatar_bytes = f.read()

    print(f"Avatar size: {len(avatar_bytes) / 1024:.1f} KB")

    # Create a minimal client just to set the avatar
    intents = discord.Intents.default()
    client = discord.Client(intents=intents)

    @client.event
    async def on_ready():
        print(f"Connected as {client.user}")
        try:
            await client.user.edit(avatar=avatar_bytes)
            print("Avatar updated successfully!")
        except discord.HTTPException as e:
            print(f"Error updating avatar: {e}")
            if "rate limit" in str(e).lower():
                print("Note: Discord rate limits avatar changes. Try again later.")
        except Exception as e:
            print(f"Unexpected error: {e}")
        finally:
            await client.close()

    # Run the client
    try:
        await client.start(config.discord.token)
    except discord.LoginFailure:
        print("Error: Invalid bot token")
        return False

    return True


if __name__ == "__main__":
    print("Setting bot avatar...")
    asyncio.run(set_avatar())
