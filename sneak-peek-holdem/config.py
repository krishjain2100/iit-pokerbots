import os
import sys

PYTHON_CMD = sys.executable  # the Python that runs engine.py also runs the bots
BOTS_FOLDER = os.path.abspath('./bots')

BOT_1_NAME = 'BotA'
BOT_1_FILE = os.path.join(BOTS_FOLDER, 'final.py')

BOT_2_NAME = 'BotB'
BOT_2_FILE = os.path.join(BOTS_FOLDER, 'example.py')

# Match logs are written here
GAME_LOG_FOLDER = './logs'
