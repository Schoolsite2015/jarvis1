"""Loads and validates declarative workflow recipes for Desktop Operator."""

import json
from pathlib import Path

from backend.core.logging import get_logger
from backend.operator.models import WorkflowRecipe

logger = get_logger("operator.recipes")

RECIPES_DIR = Path(__file__).parent / "recipes"


def load_recipes() -> dict[str, WorkflowRecipe]:
    """Load all JSON declarative recipes from recipes/ directory."""
    recipes: dict[str, WorkflowRecipe] = {}
    if not RECIPES_DIR.exists():
        logger.warning("Recipes directory does not exist: %s", RECIPES_DIR)
        return recipes

    for p in RECIPES_DIR.glob("*.json"):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            recipe = WorkflowRecipe(**data)
            recipes[recipe.recipe_name] = recipe
            logger.debug("Loaded workflow recipe: %s", recipe.recipe_name)
        except Exception as e:
            logger.error("Failed loading recipe from %s: %s", p.name, e)

    return recipes


def get_recipe(recipe_name: str) -> WorkflowRecipe | None:
    """Retrieve recipe by name."""
    recipes = load_recipes()
    return recipes.get(recipe_name)
