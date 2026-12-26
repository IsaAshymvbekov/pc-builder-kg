"""robots.txt per RFC 9309. The standard library ignores `*` and `$`, so `Disallow: /*?*` would not work."""
import re


class Robots:
    def __init__(self, text: str):
        self.groups: list[tuple[list[str], list[tuple[bool, str]], list[float]]] = []
        agents, fresh = [], False
        for line in text.splitlines():
            key, _, value = line.split("#", 1)[0].partition(":")
            key, value = key.strip().lower(), value.strip()
            if key == "user-agent":
                if not fresh:
                    agents = []
                    self.groups.append((agents, [], []))
                agents.append(value.lower())
                fresh = True
            elif self.groups and key in ("allow", "disallow"):
                fresh = False
                if value:
                    self.groups[-1][1].append((key == "allow", value))
            elif self.groups and key == "crawl-delay":
                fresh = False
                try:
                    self.groups[-1][2].append(float(value))
                except ValueError:
                    pass

    def _mine(self, agent: str):
        name = agent.split("/")[0].lower()
        named = [g for g in self.groups if any(a != "*" and a and a in name for a in g[0])]
        return named or [g for g in self.groups if "*" in g[0]]

    @staticmethod
    def _matches(rule: str, path: str) -> bool:
        end = rule.endswith("$")
        pattern = ".*".join(re.escape(p) for p in rule.rstrip("$").split("*"))
        return re.match(pattern + ("$" if end else ""), path) is not None

    def allows(self, agent: str, path: str) -> bool:
        hits = [(len(rule), allow) for g in self._mine(agent) for allow, rule in g[1] if self._matches(rule, path)]
        return max(hits)[1] if hits else True  # longest rule wins; on a tie, allow

    def delay(self, agent: str) -> float:
        return max((d for g in self._mine(agent) for d in g[2]), default=0.0)
