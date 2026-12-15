import { apiClient } from "./client";

export interface Recipe {
  food_id: number;
  name: string;
  minutes: number;
  servings: number;
  ingredients: string[];
  steps: string[];
  matched: string[];
  missing: string[];
  coverage: number;
}

export interface RecipeResults {
  catalog_size: number;
  suggestions: Recipe[];
}

interface RecipeStats {
  catalog_size: number;
  searches: number;
  with_results: number;
  full_matches: number;
}

export function suggestRecipes(
  ingredients: string[],
  maxMinutes: number | undefined,
  signal: AbortSignal,
): Promise<RecipeResults> {
  return apiClient.request("/recipes/suggestions", {
    authenticated: false,
    method: "POST",
    signal,
    body: JSON.stringify({ ingredients, max_minutes: maxMinutes }),
  });
}

export function getRecipeStats(signal: AbortSignal): Promise<RecipeStats> {
  return apiClient.request("/admin/recipes/stats", { signal });
}
