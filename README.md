# Discord Productivity Bot

A lightweight Discord bot that tracks how long members stay in voice channels and generates a daily attendance report for study groups.

## Features

- Logs voice channel sessions per user.
- Generates a daily attendance report with total time spent in voice channels.
- Handles channel moves and ongoing sessions gracefully.

## Setup

1. **Create a Discord application + bot** and invite it to your server with the `Read Messages`, `Send Messages`, and `View Channels` permissions. Voice state tracking requires the **Server Members Intent** and **Voice States Intent**.
2. **Install dependencies**:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Configure environment variables**:

   ```bash
   export DISCORD_TOKEN="your-bot-token"
   export TIMEZONE="UTC"  # optional, defaults to UTC
   ```

4. **Run the bot**:

   ```bash
   python bot.py
   ```

## Commands

- `!attendance` — Show today’s attendance (based on the configured timezone).
- `!attendance YYYY-MM-DD` — Show attendance for a specific date.

The bot reports total time spent in voice channels per user for the chosen date.

## Data Storage

Sessions are stored in `attendance.sqlite3` in the project root. Remove this file to reset history.
