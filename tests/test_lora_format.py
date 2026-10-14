"""Offline tests for the Assignment 6 LoRA data formatting (no course data, model or GPU).

Run: python -m unittest discover -s tests -v
The loss-mask test needs `transformers` + `tokenizers` and is skipped without them.
"""
import json
import unittest

from src import data_guard as g
from src.lora import sft_format as f
from src.lora.eval_adapter import parse_route, BILLING, FRAUD
from tests.test_data_guard import row


def p3(i, **kw):      # fraud wording, Billing owner -> stratum A
    return row(course_record_id=f"DEV-A{i:04d}", case_id=f"a{i}", fraud_indicator="Yes",
               consumer_complaint_narrative=f"Merchant called it fraud but I made purchase {i}.", **kw)


def fraud(i):         # stratum B
    return row(course_record_id=f"DEV-B{i:04d}", case_id=f"b{i}", fraud_indicator="Yes",
               routing_destination="Card Fraud & Security",
               consumer_complaint_narrative=f"Unauthorized charge number {i} on my card.")


def billing(i):       # stratum C
    return row(course_record_id=f"DEV-C{i:04d}", case_id=f"c{i}",
               consumer_complaint_narrative=f"Refund {i} never posted after the return.")


ADJ = {f"DEV-A{i:04d}": {"team_route": "Card Billing Disputes", "route_status": "agreed"} for i in range(3)}


class Split(unittest.TestCase):
    def setUp(self):
        self.rows = [p3(i) for i in range(3)] + [fraud(i) for i in range(6)] + [billing(i) for i in range(6)]

    def test_p3_is_eval_only_and_controls_are_held_aside(self):
        train, evals = f.build_split(self.rows, ADJ, seed=6, per_stratum=2)
        self.assertFalse([r for r in train if r["stratum"] == f.P3])
        self.assertEqual(sum(r["stratum"] == f.P3 for r in evals), 3)
        self.assertEqual(len(evals), 3 + 2 + 2)
        self.assertEqual(len(train), 15 - 7)

    def test_split_is_reproducible(self):
        a = f.build_split(self.rows, ADJ, seed=6, per_stratum=2)[1]
        b = f.build_split(self.rows, ADJ, seed=6, per_stratum=2)[1]
        self.assertEqual([r["id"] for r in a], [r["id"] for r in b])

    def test_model_sees_narrative_only(self):
        train, _ = f.build_split(self.rows, ADJ, seed=6, per_stratum=2)
        for r in train:
            user = r["messages"][-1]["content"]
            self.assertNotIn("Card Fraud", user)
            self.assertNotIn("fraud_indicator", user)

    def test_target_uses_intake_review_not_post_outcome(self):
        r = billing(9)
        r.update(human_review_required="Yes", consumer_disputed="Yes")   # Yes only because of the later dispute
        train, _ = f.build_split([r] + self.rows, ADJ, seed=6, per_stratum=2)
        rec = next(x for x in train if x["id"] == "DEV-C0009")
        self.assertFalse(json.loads(rec["target"])["human_review_required"])

    def test_missing_adjudication_is_refused(self):
        with self.assertRaises(g.DataGuardError):
            f.build_split(self.rows, {}, seed=6, per_stratum=2)

    def test_duplicates_collapse_before_split(self):
        dup = billing(1)
        dup.update(course_record_id="DEV-C9999", case_id="c9999")
        kept, dropped = f.dedup_within_dev(self.rows + [dup])
        self.assertEqual(dropped, [("DEV-C9999", "DEV-C0001")])
        self.assertEqual(len(kept), len(self.rows))

    def test_leak_between_train_and_eval_is_refused(self):
        train, evals = f.build_split(self.rows, ADJ, seed=6, per_stratum=2)
        train.append(dict(evals[0], split="train"))
        with self.assertRaises(g.DataGuardError):
            f.check_split(train, evals, ADJ)


class Parse(unittest.TestCase):
    def test_parse_variants(self):
        self.assertEqual(parse_route('{"recommended_routing": "Card Fraud & Security", '
                                     '"human_review_required": true}')[:2], (FRAUD, True))
        self.assertEqual(parse_route('Sure! {"recommended_routing": "Billing Disputes"}')[0], BILLING)
        self.assertEqual(parse_route("no json here")[2], "failed")
        self.assertEqual(parse_route('{"recommended_routing": "Other"}')[2], "invalid")


class LossMask(unittest.TestCase):
    def test_prompt_tokens_are_masked(self):
        try:
            from tokenizers import Tokenizer, models, pre_tokenizers, trainers, decoders
            from transformers import PreTrainedTokenizerFast
        except ImportError:
            self.skipTest("transformers/tokenizers not installed")
        from src.lora.train_lora import encode_example
        rec = f.build_split([p3(0), fraud(0), fraud(1), billing(0), billing(1)], ADJ, 6, 0)[0][0]
        tk = Tokenizer(models.BPE(unk_token="<unk>"))
        tk.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
        tk.decoder = decoders.ByteLevel()
        tk.train_from_iterator([m["content"] for m in rec["messages"]] + [rec["target"]],
                               trainers.BpeTrainer(vocab_size=300, special_tokens=["<unk>", "<e>"],
                                                   initial_alphabet=pre_tokenizers.ByteLevel.alphabet()))
        tok = PreTrainedTokenizerFast(tokenizer_object=tk, unk_token="<unk>", eos_token="<e>")
        tok.chat_template = ("{% for m in messages %}[{{ m['role'] }}] {{ m['content'] }}<e>{% endfor %}"
                             "{% if add_generation_prompt %}[assistant] {% endif %}")
        ids, labels, truncated = encode_example(tok, rec, max_len=4096)
        answer = [t for t in labels if t != -100]
        self.assertFalse(truncated)
        self.assertEqual(tok.decode(answer), rec["target"] + "<e>")
        self.assertEqual(len(ids), len(labels))


if __name__ == "__main__":
    unittest.main()
