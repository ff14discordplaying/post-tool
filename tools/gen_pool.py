"""主役の一覧(people_*.json)を、Claude に頼んでふやす。
使い方: python tools\\gen_pool.py <チャンネルID> <ふやす数>
既存の名前と重ならないものだけを足す。AI には名前の一覧だけを渡す(秘密は渡さない)。"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from vpost import script as sc  # noqa: E402

STYLES = [
    "soft watercolor illustration, warm light, gentle tones",
    "vintage blueprint style illustration, sepia and cyan, technical drawing lines",
    "renaissance oil painting, chiaroscuro, warm earth tones",
    "dramatic monochrome charcoal illustration, high contrast, film grain",
    "modern cinematic photo-realistic, golden hour light, shallow depth of field",
    "flat vector illustration, bold shapes, pastel colors",
]

ASK = {
    "meigen": ("偉人・有名人(故人から存命の人まで、国や分野がかたよらないように。日本人も外国人も)。"
               "名言や世界を動かした行動が、確かな資料で確認できる人だけ。", True),
    "hakken": ("世界を変えた発明・発見・技術・しくみ(医学、物理、乗り物、通信、食べ物、文字や数など、分野を散らす)。"
               "1つの名前は短い名詞で。", False),
    "zatsugaku": ("動物のふしぎな体やくらしの話題。名前は「猫のひげ」「ペンギンの羽」のような、短い名詞句。"
                  "犬・猫などの身近な動物から、海や森や空の動物まで散らす。病気や治療の話題は避ける。", False),
    "sekai": ("世界の地理と文化のふしぎな場所や風習(自然、町、建物、祭り、食文化)。名前は場所や文化の名前。"
              "政治・宗教の争い・戦争の話題は避ける。各地域(アジア、欧州、アフリカ、南北アメリカ、オセアニア)に散らす。", False),
}


def main() -> None:
    cid, want = sys.argv[1], int(sys.argv[2])
    f = ROOT / "channels" / f"people_{cid}.json"
    pool = json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else []
    have = {p["name"] for p in pool}
    what, living = ASK[cid]
    added = 0
    for _ in range(4):
        if added >= want:
            break
        n = min(30, want - added)
        prompt = (f"動画チャンネル用の「主役」の候補を、日本語で{n}個、JSONの配列だけで返してください。説明や ``` は付けない。\n"
                  f"条件: {what}\n形式: " + ('[{"name": "名前", "field": "分野(短く)", "living": true か false}, ...]' if living
                                          else '[{"name": "名前", "field": "分野(短く)"}, ...]') +
                  "\n既にあるので、これらは入れない: " + "、".join(sorted(have)))
        txt = sc.call_claude(prompt, "sonnet")
        import re
        m = re.search(r"\[.*\]", txt, re.S)
        if not m:
            continue
        for p in json.loads(m.group(0)):
            name = str(p.get("name", "")).strip()
            if not name or name in have or len(name) > 30:
                continue
            item = {"name": name, "field": str(p.get("field", "")).strip()[:20] or "その他"}
            if living and p.get("living"):
                item["living"] = True
            item["art_style"] = STYLES[int(hashlib.sha1(name.encode()).hexdigest(), 16) % len(STYLES)]
            pool.append(item)
            have.add(name)
            added += 1
    f.write_text(json.dumps(pool, ensure_ascii=False, indent=2), encoding="utf-8")
    print(cid, "追加", added, "合計", len(pool))


if __name__ == "__main__":
    main()
