"""Ask one question. python ask.py "سؤالك" [mock|gemini]. gemini needs env GEMINI_API_KEY (not set up yet)."""
import sys
from qa import ask
from providers import get_provider
r = ask(sys.argv[1], get_provider(sys.argv[2] if len(sys.argv) > 2 else "mock"))
print(r["answer"]); print("\n[grounded=%s]" % r["grounded"])
