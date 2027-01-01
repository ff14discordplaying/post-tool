import json, tempfile, unittest
from pathlib import Path
from datetime import date
from vpost import script as sc, posting, render, daily

OK = {"title": "t", "post_text": "紹介文", "scenes": [{"text": "あ"}, {"text": "い"}, {"text": "う"}]}


class T(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(sc.validate(OK), [])

    def test_too_few_scenes(self):
        self.assertTrue(sc.validate(dict(OK, scenes=[{"text": "あ"}])))

    def test_long_post(self):
        self.assertTrue(sc.validate(dict(OK, post_text="あ" * 141)))

    def test_personal_info(self):
        self.assertTrue(sc.validate(dict(OK, post_text="mail a@b.com")))
        self.assertEqual(sc.mask("03-1234-5678"), "[電話]")

    def test_parse_json_with_noise(self):
        self.assertEqual(sc.parse_json('前置き {"a": 1} 後'), {"a": 1})

    def test_props_frames(self):
        p = render.build_props(OK, [{"file": "s01.wav", "seconds": 1.0}] * 3)
        self.assertEqual(p["scenes"][0]["frames"], round((1.0 + render.PAD_SEC) * 30))

    def test_export_needs_approval(self):
        with tempfile.TemporaryDirectory() as d:
            j = Path(d); (j / "video.mp4").write_bytes(b"x")
            posting.enqueue(j, OK, j / "video.mp4")
            with self.assertRaises(PermissionError):
                posting.export(j)
            posting.approve(j)
            self.assertEqual(posting.read(j)["status"], "approved")


class D(unittest.TestCase):
    def test_pick_is_stable_and_avoids_recent(self):
        ch = daily.load_channel("meigen")
        d = date(2026, 12, 25)
        a = daily.pick_person(ch, [], d)
        self.assertEqual(a, daily.pick_person(ch, [], d))
        b = daily.pick_person(ch, [{"name": a["name"], "date": "2026-12-20"}], d)
        self.assertNotEqual(a["name"], b["name"])

    def test_style_fixed_per_person(self):
        ch = daily.load_channel("meigen")
        pool = json.loads((daily.CHANNELS / ch["people"]).read_text(encoding="utf-8-sig"))
        self.assertTrue(all(p.get("art_style") for p in pool))
        self.assertIn("ukiyo-e", daily.style_for(ch, {"name": "坂本龍馬", "field": "指定"}))
        self.assertEqual(daily.style_for(ch, {"name": "知らない人", "field": "x"}), "")

    def test_uncertain_quote_rejected(self):
        d = {"facts": ["x"], "scenes": [{"text": "a", "yomi": "あ"}],
             "quotes": [{"text": "q", "source": "", "certain": False}]}
        self.assertTrue(daily.check_extra(d))
        d["quotes"] = [{"text": "q", "source": "本1990", "certain": True}]
        self.assertEqual(daily.check_extra(d), [])
        d["scenes"][0]["yomi"] = ""
        self.assertTrue(daily.check_extra(d))


class R(unittest.TestCase):
    def test_is_bad(self):
        from vpost import readcheck as rc
        self.assertFalse(rc.is_bad("2014年ソチ五輪で金メダル", "2014年ソチ五輪で金メダル"))
        self.assertTrue(rc.is_bad("はにゅうゆづるさんのあゆみ", "はにうむすびげんさんのあゆみ"))

    def test_fix_loop_uses_heard_text(self):
        from vpost import readcheck as rc
        heard = {"n": 0}

        def listen(p):
            heard["n"] += 1
            return "ハニウム・スビゲンさん" if heard["n"] <= 2 else "はにゅう、ゆづる、さん"
        spoken = []
        scenes = [{"text": "羽生結弦さん", "yomi": "はにゅうゆづるさん"}]
        audio, notes = rc.review_and_fix(
            scenes, Path(tempfile.mkdtemp()), listen_fn=listen,
            speak_fn=lambda t, f: spoken.append(t) or 1.0,
            claude_fn=lambda prompt, model: '{"yomi": "はにゅう、ゆづる、さん"}')
        self.assertEqual(notes, [])
        self.assertEqual(scenes[0]["yomi"], "はにゅう、ゆづる、さん")
        # 1回目は漢字まじりの自然な文、2回目は台本の読み、3回目は AI が直した読み
        self.assertEqual(spoken, ["羽生結弦さん", "はにゅうゆづるさん", "はにゅう、ゆづる、さん"])

    def test_natural_text_first_and_yomi_dropped_when_ok(self):
        from vpost import readcheck as rc
        scenes = [{"text": "五輪で金メダル", "yomi": "ごりんできんめだる"}]
        spoken = []
        audio, notes = rc.review_and_fix(
            scenes, Path(tempfile.mkdtemp()), listen_fn=lambda p: "五輪で金メダル",
            speak_fn=lambda t, f: spoken.append(t) or 1.0, claude_fn=lambda prompt, model: "{}")
        self.assertEqual(spoken, ["五輪で金メダル"])
        self.assertNotIn("yomi", scenes[0])


class A(unittest.TestCase):
    def test_safe_prompt_removes_names(self):
        from vpost import aiimage
        self.assertNotIn("Steve", aiimage.safe_prompt("Steve Jobs on stage at dawn"))
        self.assertIn("dawn", aiimage.safe_prompt("a lone figure at dawn"))

    def test_safe_prompt_keeps_places_and_strips_person(self):
        from vpost import aiimage
        p = aiimage.safe_prompt("Sakamoto Ryoma silhouette on an Edo Period bridge", ["Sakamoto Ryoma", "Ryoma"])
        self.assertNotIn("Ryoma", p)
        self.assertIn("Edo Period", p)

    def test_other_person_query(self):
        from vpost import aiimage
        self.assertTrue(aiimage.is_other_person("Saigo Takamori", "Sakamoto Ryoma"))
        self.assertFalse(aiimage.is_other_person("Sakamoto Ryoma", "Sakamoto Ryoma"))
        self.assertFalse(aiimage.is_other_person("Kameyama Shachu", "Sakamoto Ryoma"))
        self.assertFalse(aiimage.is_other_person("Nagasaki Harbor", "Sakamoto Ryoma"))

    def test_generate_collects_files(self):
        from vpost import aiimage
        d = Path(tempfile.mkdtemp())

        def fake(cmd, **kw):
            (d / "a02.png").write_bytes(b"x")
            class R: returncode = 0; stdout = ""; stderr = ""
            return R()
        r = aiimage.generate([(2, "dawn"), (3, "dusk")], d, run=fake)
        self.assertEqual(list(r), [2])
        self.assertIn("AI", r[2]["credit"])

    def test_no_fallback_leaves_gap(self):
        from vpost import images
        r = images.fetch_for_scenes(["x", None], Path(tempfile.mkdtemp()),
                                    search_fn=lambda q: [{"url": "u1", "credit": "c"}],
                                    get_fn=lambda u, t: b"i", fallback=False)
        self.assertEqual([bool(x) for x in r], [True, False])


class I(unittest.TestCase):
    def test_license_filter(self):
        from vpost import images
        for ok in ("Public domain", "CC0", "CC BY 2.0", "CC BY 4.0"):
            self.assertTrue(images.license_ok(ok), ok)
        for ng in ("CC BY-SA 4.0", "CC BY-ND 2.0", "CC BY-NC 2.0", "", "Fair use"):
            self.assertFalse(images.license_ok(ng), ng)

    def test_relevant(self):
        from vpost import images
        self.assertTrue(images.relevant("File:Walt Disney 1946.jpg", "Walt Disney"))
        self.assertFalse(images.relevant("File:Farrah Fawcett 1977.jpg", "vintage 1950s television"))
        self.assertTrue(images.relevant("File:Disneyland Castle.jpg", "Disneyland"))

    def test_fetch_no_repeat_and_credit(self):
        from vpost import images
        cands = [{"url": "u1", "credit": "© A / CC BY 2.0 / Wikimedia Commons"},
                 {"url": "u2", "credit": "© B / CC BY 4.0 / Wikimedia Commons"}]
        r = images.fetch_for_scenes(["x", "x", "x", ""], Path(tempfile.mkdtemp()),
                                    search_fn=lambda q: cands, get_fn=lambda u, t: b"img")
        self.assertEqual([bool(x) for x in r], [True, True, True, True])
        self.assertIn("©", r[0]["credit"])
        self.assertTrue(all(a["file"] != b["file"] for a, b in zip(r, r[1:])))


class Y(unittest.TestCase):
    def _job(self, notes=None):
        d = Path(tempfile.mkdtemp())
        (d / "video.mp4").write_bytes(b"x")
        posting.enqueue(d, OK, d / "video.mp4", notes)
        return d

    def test_auto_publish_ok(self):
        r = posting.auto_publish(self._job(), "meigen", {}, uploader=lambda c, v, m: "abc123")
        self.assertEqual((r["status"], r["youtube_id"], r["approved_by"]), ("published", "abc123", "auto"))

    def test_holds_on_review_notes(self):
        called = []
        r = posting.auto_publish(self._job(["年がちがう"]), "meigen", {}, uploader=lambda *a: called.append(1))
        self.assertEqual(r["status"], "pending")
        self.assertFalse(called)

    def test_stop_file(self):
        from vpost import config
        j = self._job()
        config.DATA.mkdir(exist_ok=True)
        posting.STOP_FILE.write_text("x")
        try:
            r = posting.auto_publish(j, "meigen", {}, uploader=lambda *a: "x")
        finally:
            posting.STOP_FILE.unlink()
        self.assertEqual(r["status"], "pending")

    def test_upload_failure_keeps_approved(self):
        from vpost import youtube

        def bad(*a):
            raise youtube.YouTubeError("quota")
        r = posting.auto_publish(self._job(), "meigen", {}, uploader=bad)
        self.assertEqual(r["status"], "approved")
        self.assertIn("quota", r["hold_reason"])

    def test_meta(self):
        from vpost import youtube
        m = youtube.build_meta({"title": "あ" * 120, "text": "t"})
        self.assertLessEqual(len(m["snippet"]["title"]), 100)
        self.assertIn("AI", m["snippet"]["description"])


if __name__ == "__main__":
    unittest.main()

