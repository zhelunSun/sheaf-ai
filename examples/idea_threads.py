"""Run with a Python interpreter containing this version of Sheaf."""
from pathlib import Path
from tempfile import TemporaryDirectory

from sheaf_ai.threads.store import ThreadStore


def main():
    with TemporaryDirectory(prefix="sheaf-demo-") as folder:
        store = ThreadStore(Path(folder))
        prompt = "怎样确认我能独立完成？"
        idea = store.save("看着示范做对一次就算掌握。", "周一讨论", "1", "assistant", "proposal")
        echo = store.save("看着示范做对一次就算掌握。", "周一讨论", "2", "author", "quote")
        note = store.save("跟着做可以作为第一次练习。", "周一讨论", "3", "author")
        experience = store.save("关掉教程以后，我卡在第二步。", "周四实践", "1", "author")
        ref = store.link(
            prompt, [experience["id"], idea["id"], echo["id"]],
            "有提示和撤掉提示后，完成同一件事的表现可能不同。",
            "一次卡住也可能只因工具不同。",
        )["id"]
        print("助手曾建议：", idea_text := store.read(ref)["quotes"][1]["text"])
        print("作者引用了这句话。此时立场：", store.read(ref)["stance"]["action"])
        store.stance(ref, note["id"], "accept", "只认可跟做可用于初练")
        print("作者认可的部分：", store.read(ref)["stance"]["scope"])
        old = store.grant(ref)["token"]
        correction = store.save("要换一道题，关掉提示，再独立做一次。", "周四实践", "2", "author")
        store.stance(ref, correction["id"], "correct", "以新题上的独立表现为准")
        assert store.read(ref, token=old) is None
        token = store.grant(ref)["token"]
        result = store.recall(prompt, token=token)
        print("\n另一个助手收到的问题：", result["question"])
        print("原话：", result["quote"]["text"], "——", result["quote"]["source"])
        print("助手联想：", result["reason"])
        print("局限：", result["limitation"])
        print("作者后来修正：", store.read(ref, token=token)["stance"]["evidence"]["text"])
        store.revoke(ref)
        assert store.read(ref, token=token) is None
        store.unlink(ref)
        assert store.history("周一讨论", "1")[0]["text"] == idea_text
        print("撤权后无法继续回查。解除联系后，原话仍在。")


if __name__ == "__main__":
    main()
