"""bot.py's source with its part files, for tests that read the code.

bot.py runs its part files (bot_menus.py, bot_core.py and so on) in its own
namespace with load_bot_part(), so they are only complete together.
"""

import ast
import inspect
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PART_CALL = re.compile(r'^load_bot_part\("([A-Za-z0-9_]+\.py)"\)$', re.MULTILINE)


def bot_part_files():
    """The part files bot.py loads, in order."""
    return PART_CALL.findall((ROOT / "bot.py").read_text(encoding="utf-8"))


def combined_bot_source():
    """bot.py with each load_bot_part() call replaced by that part's code."""
    text = (ROOT / "bot.py").read_text(encoding="utf-8")
    return PART_CALL.sub(lambda match: (ROOT / match.group(1)).read_text(encoding="utf-8"), text)


def class_source(cls):
    """The source of a class defined in bot.py or one of its part files.

    inspect.getsource() looks for a class in its module's file (bot.py), so it
    can't find classes that live in a part file; their methods know the file."""
    for value in vars(cls).values():
        function = getattr(value, "__func__", value)
        code = getattr(function, "__code__", None)
        if code is None:
            continue
        path = Path(code.co_filename)
        text = path.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.ClassDef) and node.name == cls.__name__:
                return ast.get_source_segment(text, node, padded=True)
    return inspect.getsource(cls)
