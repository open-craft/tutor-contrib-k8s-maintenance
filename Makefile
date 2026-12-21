.DEFAULT_GOAL := help
.PHONY: docs
SRC_DIRS = ./tutormaintenance ./tests

# Warning: These checks are not necessarily run on every PR.
test: test-lint test-types test-format test-unit  # Run some static and unit checks.

test-unit: ## Run unit and integration tests
	pytest -v tests

test-format: ## Run code formatting tests
	ruff format --check --diff ${SRC_DIRS}

test-lint: ## Run code linting tests
	ruff check ${SRC_DIRS}

test-types: ## Run type checks.
	ty check --error-on-warning --exclude "**/templates/**" ${SRC_DIRS}

format: ## Format code
	ruff format ${SRC_DIRS}

fix-lint: ## Fix lint errors automatically
	ruff check --fix ${SRC_DIRS}

version: ## Print the current tutor-contrib-k8s-maintenance version
	@python -c 'import io, os; about = {}; exec(io.open(os.path.join("tutormaintenance", "__about__.py"), "rt", encoding="utf-8").read(), about); print(about["__version__"])'

ESCAPE = 
help: ## Print this help
	@grep -E '^([a-zA-Z_-]+:.*?## .*|######* .+)$$' Makefile \
		| sed 's/######* \(.*\)/@               $(ESCAPE)[1;31m\1$(ESCAPE)[0m/g' | tr '@' '\n' \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "\033[33m%-30s\033[0m %s\n", $$1, $$2}'
