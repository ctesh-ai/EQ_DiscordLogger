# EQ PVP Discord Bot

Real-time EverQuest PVP log parser and Discord poster for Project Quarm.

## Features

- **Real-time log monitoring** - Watches your EQ log file and posts PVP events to Discord instantly
- **Two event feeds**:
  - **NPC Kills Channel** - When players kill NPCs (boss kills with respawn timers)
  - **Gaydar Channel** - Player deaths to NPCs, PvP kills, and suicides
- **Respawn timer predictions** - Uses EQMacEmu spawn data to predict NPC respawn windows
- **Alert subscriptions** - React with 🔔 on kill messages to get DM'd when respawn window opens
- **Item drop display** - NPC kill messages show notable item drops and their chances
- **Admin tools** - Commands for managing timers, clearing channels, and log position control

## Quick Start

### 1. Create a Discord Bot

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications)
2. Click **"New Application"** and give it a name (e.g., "EQ PVP Logger")
3. Go to the **"Bot"** tab on the left
4. Click **"Add Bot"** and confirm
5. Under the bot's username, click **"Reset Token"** and copy the token
   - **Keep this token secret!** Anyone with it can control your bot.
6. Scroll down and enable **"Message Content Intent"** under Privileged Gateway Intents
7. Go to **"OAuth2"** > **"URL Generator"** on the left
8. Under "Scopes", check: `bot`, `applications.commands`
9. Under "Bot Permissions", check: `Send Messages`, `Embed Links`, `Read Message History`, `Manage Messages`, `Add Reactions`
10. Copy the generated URL at the bottom and paste it in your browser
11. Select your Discord server and authorize the bot

### 2. Get Channel and Role IDs

1. In Discord, go to **User Settings** > **Advanced** > Enable **"Developer Mode"**
2. Right-click on the channel for NPC kills and select **"Copy ID"**
3. Right-click on the channel for the Gaydar feed and select **"Copy ID"**
4. Right-click on your admin role and select **"Copy ID"**

### 3. Configure the Bot

1. Copy `config/config.template.yaml` to `config/config.yaml`
2. Edit `config/config.yaml` and fill in:
   ```yaml
   discord:
     token: "YOUR_BOT_TOKEN_HERE"
     channels:
       npc_kills: 123456789012345678  # Your NPC kills channel ID
       gaydar: 123456789012345679     # Your Gaydar channel ID
     admin_role_ids:
       - 123456789012345680           # Your admin role ID

   log_watcher:
     log_file_path: "C:/Users/YourName/EverQuest/Logs/eqlog_CharName_pq.proj.txt"
   ```

### 4. Run the Bot

**Windows:**
Simply double-click `run_bot.bat`

The first run will:
- Create a Python virtual environment
- Install dependencies
- Download and build the NPC spawn timer database
- Start the bot

**Manual (any platform):**
```bash
# Create virtual environment
python -m venv venv

# Activate it
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r tools/requirements.txt

# Build NPC timer database (first time only)
python tools/import_npc_timers.py

# Run the bot
python -m eq_pvp_bot.main
```

## Commands

### General Commands

#### `!respawn <NPC name>`
Check the respawn timer for an NPC.

```
!respawn Lord Yelinak
!respawn "The Statue of Rallos Zek"
!respawn derakor
```

Shows:
- When the NPC was last killed and by whom
- Predicted respawn window (earliest to latest)
- Current status (before window, in window, or likely spawned)
- Notable item drops from this NPC

React with 🔔 on the response to subscribe to alerts for this NPC.

#### `!showall [days]`
List all NPC kills from the last N days (default 7, max 14), sorted by longest respawn first.

```
!showall        # Last 7 days
!showall 3      # Last 3 days
```

#### `!timers`
Show all your pending respawn alert subscriptions.

```
!timers
```

#### `!clearalerts`
Clear all your pending respawn alert subscriptions.

```
!clearalerts
```

### Admin Commands

These commands require an admin role (configured in `admin_role_ids`).

#### `!triggerquake`
Mark all NPCs as repopped, clear all pending alerts, and purge messages from both channels (except pinned).

Use this after a server restart/quake or when timers are known to be out of sync.

```
!triggerquake
```

#### `!markspawned <NPC name>`
Mark a specific NPC as spawned without affecting other timers.

```
!markspawned Lord Yelinak
```

#### `!debug`
Show bot debug information including:
- Log watcher position and status
- Message queue stats
- Parser stats
- Tracked messages and alerts

```
!debug
```

#### `!reloadlog`
Reset log file position to start and re-read the entire log. Events already in the database will be skipped (deduplication).

```
!reloadlog
```

#### `!fullreload`
Clear the entire events database and re-read the log from start. All events will be re-posted. Use this when migrating to a new server/channel.

**Warning:** This clears all event history!

```
!fullreload
```

#### `!skiplog`
Skip to the end of the log file, ignoring all existing content. Only new events will be processed.

```
!skiplog
```

#### `!testalert [minutes]`
Create a test alert that fires in the specified number of minutes (default 1).

```
!testalert      # Alert in 1 minute
!testalert 5    # Alert in 5 minutes
```

#### `!subscribenpc <NPC name>`
Manually subscribe to respawn alerts for an NPC based on its last kill time.

```
!subscribenpc Lord Yelinak
```

#### `!addentry <log line>`
Manually process a log line as if it came from the log file. Useful for adding entries that were missed or from another source.

```
!addentry [Mon Dec 22 11:20:07 2025] [PVP] Parsel of <Zek> has killed Lepethida in Temple of Veeshan!
```

The log line must be in the exact EQ format with `[PVP]` tag. Supported formats:
- `[PVP] Player of <Guild> has killed NPC in Zone!` (NPC kill)
- `[PVP] Player of <Guild> has died to NPC in combat!` (death to NPC)
- `[PVP] Player of <Guild> has been killed in combat by Killer of <Guild>!` (PvP)
- `[PVP] Player of <Guild> has unalived themselves!` (suicide)

## Alert Subscriptions

When the bot posts an NPC kill message, you can react with 🔔 to subscribe to respawn alerts:

1. Find an NPC kill message in the channel
2. Click the 🔔 reaction (or add one)
3. You'll receive a DM confirming your subscription
4. When the respawn window opens, you'll get a DM alert

To unsubscribe, remove your 🔔 reaction from the message.

Use `!timers` to see all your pending alerts, or `!clearalerts` to cancel them all.

## Configuration Reference

See `config/config.template.yaml` for all available options with descriptions.

### Key Settings

| Setting | Description |
|---------|-------------|
| `discord.token` | Your bot token (or `$ENV_VAR` to read from environment) |
| `discord.channels.npc_kills` | Channel ID for NPC kill announcements |
| `discord.channels.gaydar` | Channel ID for deaths/PvP/suicides |
| `discord.admin_role_ids` | List of role IDs that can use admin commands |
| `log_watcher.log_file_path` | Full path to your EQ log file |
| `log_watcher.max_batch_size` | Lines to process per cycle (increase for large logs) |
| `database.retention_days` | How long to keep event history (default 14) |

### Large Log Files

If you have a large log file (10+ MB), increase `max_batch_size` to speed up initial processing:

```yaml
log_watcher:
  max_batch_size: 5000  # Default is 100
```

## Troubleshooting

### "Log file not found"
- Make sure the path in `config.yaml` is correct
- Use forward slashes (`/`) or double backslashes (`\\`) on Windows
- The bot will wait for the file to appear if EQ isn't running yet

### "NPC timers database not found"
- Run `python tools/import_npc_timers.py` to build it
- This requires an internet connection to download EQMacEmu data

### "Invalid Discord token"
- Make sure you copied the full token from the Discord Developer Portal
- Tokens can expire - you may need to reset it in the portal

### Bot not responding to commands
- Make sure you enabled "Message Content Intent" in the Discord Developer Portal
- Check that the bot has permission to read/send messages in the channel

### Events not posting
- Check that the channel IDs in config.yaml are correct
- Make sure the bot has "Send Messages" and "Embed Links" permissions
- Run `!debug` to check the log watcher status

### Events posting slowly / taking forever
- Your log file may be very large
- Increase `max_batch_size` in config.yaml (try 5000)
- Run `!debug` to see current position vs file size
- Use `!skiplog` to skip to end and only process new events

### Admin commands not working
- Make sure your role ID is in `admin_role_ids` in config.yaml
- Role IDs must be numbers, not role names
- Restart the bot after changing config

### Reactions not subscribing to alerts
- Reactions only work on messages posted AFTER the bot started
- Run `!respawn <NPC>` to create a fresh trackable message
- Check that you have DMs enabled from server members

## File Structure

```
EQ_DiscordLogger/
├── eq_pvp_bot/           # Bot source code
├── config/
│   ├── config.template.yaml  # Configuration template
│   └── config.yaml           # Your configuration (create this)
├── data/
│   ├── npc_timers.db         # NPC spawn timer database
│   ├── events.db             # Event history database
│   └── checkpoint.json       # Log reading position
├── logs/
│   └── bot.log               # Application logs
├── tools/
│   ├── import_npc_timers.py  # Database builder
│   └── requirements.txt      # Python dependencies
├── run_bot.bat               # Windows launcher
└── README.md                 # This file
```

## Data Sources

NPC spawn timer data is sourced from the [EQMacEmu/Server](https://github.com/EQMacEmu/Server) project's database dumps.

## License

This project is provided as-is for the Project Quarm community.
