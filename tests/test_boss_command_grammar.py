import random
import shutil
import string
import subprocess
import unittest

from cogs.boss_commands import boss_command_kind, display_pattern, possible_boss_command
from cogs.boss_generator import is_boss_trigger
from cogs.ticket_tracker import is_ticket_command


PREFIXES = ("w", "g", "o", "owo", "a.b", "+", "$?", "?????", "#", "X-y_2")
SAFE = {"i": "inspection", "t": "tickets", "ticket": "tickets", "tickets": "tickets"}


def corpus(prefix):
    rng = random.Random(36)
    for p in ("owo", prefix):
        base = p + "boss"
        for command in (base, base+" a", base+" b", base+" xyz", base+" random",
                        " \t"+p.upper()+"   BoSS\t?!  ", base+" random i t", base+"  \n",
                        base+" \ntick\nmore", base+" \u2003🤔", base+" 123 !!!", base+" t!"):
            yield command, "status"
        for other in ("say "+base, base+"es", base+"fight", base+"y", "x"+base+" b",
                      base+"_foo", base+"123", "boss", "h boss lock", "an unrelated sentence"):
            yield other, None
        for word, result in SAFE.items():
            for separator in ("", " ", "\t"):
                for rest in ("", "  ", " extra", "\nfoo bar", " !", " a b i"):
                    yield p+" BOSS"+separator+word.upper()+rest, result

        # Independent oracle: decide from the literal first token, not the trie.
        tokens = ["ti", "tic", "tick", "ticke", "ticketss", "tix", "ticket.", "i?",
                  "tickets!", "t-i", "i2", "İ", "ı", "tİcket", "tİ", "inventory", "b"]
        for _ in range(350):
            stem = rng.choice(("", "i", "t", "ti", "tic", "tick", "ticke", "ticket", "tickets"))
            tokens.append(stem + "".join(rng.choices(string.ascii_letters + string.digits +
                                                     string.punctuation, k=rng.randrange(13))))
        for token in tokens:
            separator = rng.choice((" ", "\t", "   "))
            trailing = rng.choice(("", "  ", " xyz\nextra")) if token else ""
            yield base + separator + token + trailing, SAFE.get(token.lower(), "status")


class BossCommandTests(unittest.TestCase):
    def test_command_and_reader_parity(self):
        for prefix in PREFIXES:
            pattern = display_pattern(prefix)
            self.assertLessEqual(len(pattern), 260)
            for text, expected in corpus(prefix):
                self.assertEqual(boss_command_kind(text, prefix), expected, text)
                if expected:
                    self.assertTrue(possible_boss_command(text), text)
                self.assertEqual(is_boss_trigger(text, prefix), expected == "inspection", text)
                self.assertEqual(is_ticket_command(text, prefix), expected == "tickets", text)
        self.assertIsNone(boss_command_kind("wboss b", "o"))
        self.assertIsNone(boss_command_kind("aXbboss xyz", "a.b"))

    @unittest.skipUnless(shutil.which("rg"), "ripgrep required for Rust parity")
    def test_rust_regex_matches_python_on_whole_messages(self):
        # NUL separates complete Discord messages including embedded line breaks.
        for prefix in PREFIXES:
            cases = list(corpus(prefix))
            matched = subprocess.run(
                ["rg", "--no-config", "--engine", "default", "--null-data", "--text",
                 "-e", display_pattern(prefix), "-"],
                input=b"".join(text.encode() + b"\0" for text, _ in cases),
                capture_output=True, check=True, timeout=10,
            ).stdout.decode().split("\0")[:-1]
            expected = [text for text, kind in cases if kind == "status"]
            python = [text for text, _ in cases if boss_command_kind(text, prefix) == "status"]
            self.assertEqual(matched, expected, prefix)
            self.assertEqual(matched, python, prefix)
