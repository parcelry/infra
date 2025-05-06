OVERLAYS := gke staging production
KUBECONFORM ?= kubeconform

.PHONY: build validate test lint e2e

build:
	@for o in $(OVERLAYS); do kubectl kustomize k8s/overlays/$$o > /dev/null && echo "ok $$o"; done

validate:
	@for o in $(OVERLAYS); do kubectl kustomize k8s/overlays/$$o | $(KUBECONFORM) -strict -summary -ignore-missing-schemas -kubernetes-version 1.30.0 -; done

test:
	python -m pytest -q tests

lint:
	shellcheck scripts/*.sh

e2e:
	scripts/e2e.sh
