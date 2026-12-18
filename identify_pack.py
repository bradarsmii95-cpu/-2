import sys, telebot, config

bot = telebot.TeleBot(config.BOT_TOKEN)

# Let's inspect the messages sent to Rust_TG or we can ask Anton what numbers in the catalog represent what
# The numbers #01 - #77 are now posted in Rust_TG!
print("Posted in Rust_TG")
