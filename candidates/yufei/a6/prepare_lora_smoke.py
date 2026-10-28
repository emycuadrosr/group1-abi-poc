"""Freeze a small, leakage-controlled LoRA checkpoint experiment from Development only."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.data_guard import annotate, fingerprint, in_scope, load_development, load_heldout_hashes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--development', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    if 'heldout' in Path(a.development).name.lower().replace('_', ''):
        raise ValueError('Held-out file refused before opening')
    rows, load_log = load_development(a.development, load_heldout_hashes())
    scoped = in_scope(rows)
    evaluation_ids = json.loads((Path(__file__).parent/'evidence/inputs.json').read_text())
    by_id = {r['course_record_id']: r for r in scoped}
    evaluation = [by_id[cid] for cid in evaluation_ids]
    seen = {fingerprint(r['consumer_complaint_narrative']) for r in evaluation}
    train = []
    strata = [('Card Billing Disputes', 'No'), ('Card Billing Disputes', 'Yes'),
              ('Card Fraud & Security', 'Yes')]
    for route, review in strata:
        pool = [r for r in scoped if r['label_status'] == 'Clear'
                and r['routing_destination'] == route and r['human_review_required'] == review
                and annotate(r)['review_post_outcome_only'] == 'No'
                and 25 <= len(r['consumer_complaint_narrative'].split()) <= 120
                and fingerprint(r['consumer_complaint_narrative']) not in seen]
        pool.sort(key=lambda r: hashlib.sha256(('a6-lora-v1:'+r['course_record_id']).encode()).hexdigest())
        selected = 0
        for r in pool:
            fp = fingerprint(r['consumer_complaint_narrative'])
            if fp in seen:
                continue
            train.append(r)
            seen.add(fp)
            selected += 1
            if selected == 8:
                break
        if selected != 8:
            raise ValueError('Insufficient distinct examples in training stratum')
    def record(r):
        return {'id': r['course_record_id'], 'narrative': r['consumer_complaint_narrative'],
                'target': {'recommended_routing': r['routing_destination'],
                           'human_review_required': r['human_review_required'] == 'Yes'},
                'metadata': {'dataset_split': r['dataset_split'], 'label_status': r['label_status'],
                             **annotate(r)}}
    dataset = {'train': [record(r) for r in train], 'evaluation': [record(r) for r in evaluation],
               'source_load_log': load_log, 'source_sha256': hashlib.sha256(Path(a.development).read_bytes()).hexdigest(),
               'note': 'Development diagnostic cases only; course-created references are provisional. Held-out CSV never opened.'}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out/'lora_data.json').write_text(json.dumps(dataset, ensure_ascii=False, indent=2)+'\n')
    config = {'experiment': 'a6-lora-checkpoint-v1', 'seed': 42,
              'model_path': '/mnt/nas/models/approved/qwen2.5-0.5b-instruct',
              'dtype': 'bfloat16', 'attention_implementation': 'eager',
              'r': 8, 'lora_alpha': 16, 'lora_dropout': 0.0,
              'target_modules': ['q_proj', 'v_proj'], 'bias': 'none', 'task_type': 'CAUSAL_LM',
              'steps': 24, 'batch_size': 1, 'gradient_accumulation': 1,
              'learning_rate': 0.0002, 'weight_decay': 0.0, 'max_length': 512,
              'max_new_tokens': 96, 'do_sample': False,
              'train_n': 24, 'evaluation_n': 8,
              'data_sha256': hashlib.sha256((out/'lora_data.json').read_bytes()).hexdigest(),
              'train_ids': [r['course_record_id'] for r in train],
              'evaluation_ids': list(evaluation_ids),
              'decision_rule': 'Checkpoint contribution passes only if saved/reloaded adapter tensors match exactly and all 8 greedy adapted outputs are identical before/after reload. '
                               'A pilot performance gain would require at least 2 more reference-agreeing routes than the prompted arm, no additional missed Fraud-reference routes or review-Yes cases, and no extra invalid JSON. '
                               'Even a pass only supports a larger internal Development test, never integration or a generalization claim.'}
    (out/'lora_config.json').write_text(json.dumps(config, indent=2)+'\n')
    print(json.dumps({'train_n': len(train), 'evaluation_n': len(evaluation),
                      'data_sha256': config['data_sha256']}, indent=2))


if __name__ == '__main__':
    main()
