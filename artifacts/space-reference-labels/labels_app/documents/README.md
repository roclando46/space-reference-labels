# Staff guide source and refresh

Edit [`staff-guide.html`](staff-guide.html), which is the canonical editable
source for the staff guide. Keep the app steps and safety notices aligned with
the current interface and approved Trust procedures.

From the repository root, run:

```sh
bash scripts/build-staff-guide.sh
```

The script stamps the current revision date into the guide, creates
`generated-artifacts/space-reference-labels-user-guide.pdf`, and refreshes
`staff-guide.pdf`, the PDF served by the app at `/help/guide`. It requires
Chromium with headless PDF printing support.
