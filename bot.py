import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands

DATABASE_PATH = os.getenv("ATTENDANCE_DB", "attendance.sqlite3")
TIMEZONE_NAME = os.getenv("TIMEZONE", "UTC")


@dataclass(frozen=True)
class DateRange:
    start: datetime
    end: datetime


def ensure_db() -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                start_ts INTEGER NOT NULL,
                end_ts INTEGER
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_voice_sessions_date ON voice_sessions (start_ts, end_ts)"
        )


def now_utc() -> datetime:
    return datetime.now(tz=ZoneInfo("UTC"))


def to_epoch_seconds(value: datetime) -> int:
    return int(value.timestamp())


def from_epoch_seconds(value: int) -> datetime:
    return datetime.fromtimestamp(value, tz=ZoneInfo("UTC"))


def get_date_range(date: datetime, tz: ZoneInfo) -> DateRange:
    local = date.astimezone(tz)
    start = datetime(year=local.year, month=local.month, day=local.day, tzinfo=tz)
    end = start + timedelta(days=1)
    return DateRange(start=start, end=end)


def open_session(guild_id: int, user_id: int, channel_id: int, start_time: datetime) -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            INSERT INTO voice_sessions (guild_id, user_id, channel_id, start_ts, end_ts)
            VALUES (?, ?, ?, ?, NULL)
            """,
            (guild_id, user_id, channel_id, to_epoch_seconds(start_time)),
        )


def close_sessions(guild_id: int, user_id: int, end_time: datetime) -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            UPDATE voice_sessions
            SET end_ts = ?
            WHERE guild_id = ?
              AND user_id = ?
              AND end_ts IS NULL
            """,
            (to_epoch_seconds(end_time), guild_id, user_id),
        )


def fetch_sessions(guild_id: int, date_range: DateRange) -> list[tuple[int, int, int | None]]:
    with sqlite3.connect(DATABASE_PATH) as connection:
        rows = connection.execute(
            """
            SELECT user_id, start_ts, end_ts
            FROM voice_sessions
            WHERE guild_id = ?
              AND start_ts < ?
              AND (end_ts IS NULL OR end_ts > ?)
            """,
            (
                guild_id,
                to_epoch_seconds(date_range.end.astimezone(ZoneInfo("UTC"))),
                to_epoch_seconds(date_range.start.astimezone(ZoneInfo("UTC"))),
            ),
        ).fetchall()
    return [(row[0], row[1], row[2]) for row in rows]


def format_duration(seconds: int) -> str:
    hours, remainder = divmod(seconds, 3600)
    minutes, _ = divmod(remainder, 60)
    return f"{hours}h {minutes}m"


def compute_attendance(sessions: list[tuple[int, int, int | None]], date_range: DateRange) -> dict[int, int]:
    totals: dict[int, int] = {}
    start_utc = date_range.start.astimezone(ZoneInfo("UTC"))
    end_utc = date_range.end.astimezone(ZoneInfo("UTC"))

    for user_id, start_ts, end_ts in sessions:
        session_start = from_epoch_seconds(start_ts)
        session_end = from_epoch_seconds(end_ts) if end_ts is not None else now_utc()
        overlap_start = max(session_start, start_utc)
        overlap_end = min(session_end, end_utc)
        if overlap_end <= overlap_start:
            continue
        totals[user_id] = totals.get(user_id, 0) + int((overlap_end - overlap_start).total_seconds())

    return totals


intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready() -> None:
    ensure_db()
    print(f"Logged in as {bot.user}")


@bot.event
async def on_voice_state_update(
    member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
) -> None:
    if member.bot:
        return

    if before.channel is None and after.channel is not None:
        open_session(member.guild.id, member.id, after.channel.id, now_utc())
        return

    if before.channel is not None and after.channel is None:
        close_sessions(member.guild.id, member.id, now_utc())
        return

    if before.channel is not None and after.channel is not None:
        if before.channel.id != after.channel.id:
            close_sessions(member.guild.id, member.id, now_utc())
            open_session(member.guild.id, member.id, after.channel.id, now_utc())


@bot.command(name="attendance")
async def attendance_command(ctx: commands.Context, date_value: str | None = None) -> None:
    tz = ZoneInfo(TIMEZONE_NAME)

    if date_value:
        try:
            date = datetime.fromisoformat(date_value)
        except ValueError:
            await ctx.send("Please provide a date in YYYY-MM-DD format.")
            return
    else:
        date = datetime.now(tz=tz)

    date_range = get_date_range(date, tz)
    sessions = fetch_sessions(ctx.guild.id, date_range)
    totals = compute_attendance(sessions, date_range)

    if not totals:
        await ctx.send("No attendance data found for that date.")
        return

    lines = []
    for user_id, seconds in sorted(totals.items(), key=lambda item: item[1], reverse=True):
        member = ctx.guild.get_member(user_id)
        name = member.display_name if member else f"<@{user_id}>"
        lines.append(f"- **{name}**: {format_duration(seconds)}")

    formatted_date = date_range.start.strftime("%Y-%m-%d")
    message = "\n".join([f"Attendance for **{formatted_date}**:"] + lines)
    await ctx.send(message)


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("DISCORD_TOKEN is not set.")

    ensure_db()
    bot.run(token)
