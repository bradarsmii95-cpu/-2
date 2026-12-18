#!/bin/bash
cd /root/rust_game_bot
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
fi
exec /root/rust_raid_bot/venv/bin/python bot.py
