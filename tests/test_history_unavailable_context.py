import unittest

from jplaw.history_unavailable_context import markers


class HistoricalNumberContextTests(unittest.TestCase):
    def test_marks_the_amendment_selector_and_the_old_edition_at_distinct_spans(self):
        amendment = "所得税法等の一部を改正する法律"
        law = "租税特別措置法"
        first = "平成十九年法律第六号）第十二条"
        second = "昭和三十二年法律第二十六号）第七十条の二"
        sentence = f"{amendment}（{first}の規定による改正前の{law}（{second}に規定する特例を適用する。"
        signals = []
        for reference, title in ((first, amendment), (second, law)):
            start = sentence.index(reference)
            signal, = markers(sentence, (start, start + len(reference)), title)
            signals.append((signal["role"], signal["marker"], sentence[slice(*signal["span"])]))
        self.assertEqual(signals, [("boundary-selector", "改正前", "の規定による改正前の"),
                                   ("edition-qualifier", "改正前の", "改正前の")])
        start = sentence.index(second)
        self.assertEqual(markers(sentence, (start, start + len(second)), "特別措置法"), [])

    def test_does_not_attach_old_or_repeal_markers_across_other_words_or_quotes(self):
        law = "日本国有鉄道清算事業団法"
        quote = "昭和六十一年法律第九十号）第二十六条第一項第二号"
        for prefix, tail in (("新旧", "を参照する。"), ("廃止前の事業に関する", "を参照する。"),
                             ("「廃止前の", "の規定による改正前の」と印刷する。")):
            sentence = f"{prefix}{law}（{quote}{tail}"
            start = sentence.index(quote)
            self.assertEqual(markers(sentence, (start, start + len(quote)), law), [])
        sentence = f"同法附則第七条の規定による廃止前の{law}（{quote}の業務を行う。"
        start = sentence.index(quote)
        marker, = markers(sentence, (start, start + len(quote)), law)
        self.assertEqual(marker["role"], "edition-qualifier")
        self.assertEqual(sentence[slice(*marker["title_span"])], law)


if __name__ == "__main__":
    unittest.main()
