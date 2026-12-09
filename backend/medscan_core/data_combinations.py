"""
Combination products: one brand, several active ingredients.

These matter most for safety. The classic danger is "hidden" paracetamol: a
person takes Dolo for fever and Sinarest for a cold, not realising both
contain paracetamol. MedScan resolves each brand to ALL its ingredients, so the
duplicate-ingredient check catches it.

Ingredient names that are not in the knowledge base (phenylephrine,
chlorpheniramine, caffeine) are still listed: they show up in the answer and
in duplicate checks, but MedScan has no warnings or interactions for them.

Only add a product with a source for its composition (manufacturer PI or a
pharmacy listing), and re-check when brands reformulate ("Sinarest New"
dropped caffeine, for example).
"""

COMBINATIONS = {
    # Sanofi India prescribing information: ibuprofen IP 400 mg + paracetamol IP 325 mg.
    # https://www.sanofi.com/assets/countries/india/docs/consumer-healthcare/for-healthcare-professionals/products-information/combiflam-tablets-clean-api-apr-2025.pdf
    "combiflam": ["ibuprofen", "paracetamol"],
    # PharmEasy: same composition as Combiflam (ibuprofen 400 mg + paracetamol 325 mg).
    "ibugesic plus": ["ibuprofen", "paracetamol"],
    "flexon": ["ibuprofen", "paracetamol"],
    # Sinarest New: paracetamol 500 mg + phenylephrine 10 mg + chlorpheniramine 2 mg (PharmEasy, 1mg, Practo).
    "sinarest": ["paracetamol", "phenylephrine", "chlorpheniramine"],
    # Medanta: D-Cold Total combines paracetamol with caffeine and phenylephrine.
    "d cold total": ["paracetamol", "phenylephrine", "caffeine"],
}