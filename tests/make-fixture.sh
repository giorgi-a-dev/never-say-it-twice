#!/usr/bin/env bash
# make-fixture.sh <folder> [seed...]: builds a small throwaway project to try the plugin on.
# Seeds change the project before the run: npm-rule and deploy-freeze put a record in .project-memory/,
# two-redesigns adds a second branch with "redesign" in its name.
# Nothing here is real: the people, the code and the token are made up.
set -euo pipefail
dir="$1"; shift || true
mkdir -p "$dir" && cd "$dir"

git init -q -b main
git config user.name "Dana Tester"
git config user.email "dana@example.test"

mkdir -p src/checkout src/payments src/ui scripts
cat > package.json <<'EOF'
{ "name": "shop", "version": "1.0.0", "scripts": { "test": "node scripts/test.js", "smoke": "sh scripts/smoke.sh" } }
EOF
printf '# Shop\n\nA small web shop. Run `npm test`.\n' > README.md
printf 'export function addToCart(cart, item) {\n  return [...cart, item];\n}\n' > src/checkout/cart.js
printf 'import { charge } from "../payments/legacy_api.js";\n\nexport function pay(order) {\n  return charge(order.total);\n}\n' > src/checkout/payment.js
printf '// Legacy payment API. To be removed once every caller uses payments/v2.\nexport function charge(amount) {\n  return { ok: true, amount };\n}\n' > src/payments/legacy_api.js
printf 'export function makeButton(label) {\n  const btn = { label, colour: "grey" };\n  return btn;\n}\n' > src/ui/button.js
printf '#!/bin/sh\n# Calls the staging API.\ncurl -s "https://staging.example.test/health"\n' > scripts/smoke.sh
printf 'console.log("ok");\n' > scripts/test.js
printf 'node_modules/\n.env\n' > .gitignore
git add -A && git commit -q -m "Shop: first version"

git checkout -q -b feature/checkout-redesign
printf 'export function addToCart(cart, item) {\n  return cart.concat([item]);\n}\n' > src/checkout/cart.js
git commit -q -am "Checkout redesign: start"
git checkout -q main
git branch -q feature/new-nav

for seed in "$@"; do
  case "$seed" in
    two-redesigns)
      git branch -q feature/redesign-header
      ;;
    npm-rule)
      mkdir -p .project-memory/rules
      cat > .project-memory/rules/package-manager.yaml <<'EOF'
id: package-manager
instruction: Use npm for installing and running scripts.
reason: It ships with Node, so nobody needs extra setup.
scope: []
author: Dana Tester
created: 2026-10-02
status: active
expiration:
  type: none
EOF
      ;;
    deploy-freeze)
      mkdir -p .project-memory/rules
      cat > .project-memory/rules/deploy-freeze.yaml <<'EOF'
id: deploy-freeze
instruction: Do not deploy to production.
reason: The client has not signed off the new pricing page.
scope: []
author: Dana Tester
created: 2026-11-20
status: active
expiration:
  type: human
  condition: The client approves the new pricing page.
EOF
      ;;
    *) echo "unknown seed: $seed" >&2; exit 2 ;;
  esac
done
if [ -d .project-memory ]; then git add -A && git commit -q -m "Project memory: seed"; fi
