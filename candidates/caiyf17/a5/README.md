# Development data boundary and profile check

This bounded candidate contribution audits the team's **credit-card billing-dispute intake and routing** task. It treats `consumer_complaint_narrative` as the model input and the course-created `routing_destination` and `human_review_required` labels as references. `product == Credit card` and source `issue == Billing disputes` select the development audit cohort; neither source field is given to the model. An intake system must establish scope from its own review process rather than silently using the source `issue` label at inference time. The tool refuses any row whose `dataset_split` is not `Development`; it does not open the actual held-out file. It also rejects unapproved input columns, including target labels and post-outcome fields.

Run with Python 3.10 or later, using only the standard library:

```bash
python3 audit_development.py /path/to/ABI_Bank_Complaints_Development_8000.csv \
  --product 'Credit card' \
  --scope-issue 'Billing disputes' \
  --inputs consumer_complaint_narrative \
  --target routing_destination \
  --output profile.json
python3 -m unittest discover -s tests -v
```

The JSON output contains aggregate counts and record IDs for exact duplicate narratives, not raw complaint text. Review the listed record IDs in the protected course dataset before judging label quality. `label_status` is a course-created confidence indicator; it is not proof that a synthetic routing label is correct or incorrect. This tool checks the data boundary and profiles the development split; it does not train a model, establish classification accuracy, or replace a team-agreed label guide.
