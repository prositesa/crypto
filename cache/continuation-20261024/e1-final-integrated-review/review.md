PR15 integrated final source review: HOLD (one P2)

Reviewed committed head `4d91c8c91e083e08c8e6d0bc31332714ccdee104` against accepted main `18179a117615ac7c3551859c1a6d6e09ff992a3c`. All1324 archive pins verified; ZIP `d06eb6da219ac9f099b901b4b96b8742adec118e4579fe6d98fcda6217f3629e`.

- P2 `E1-FV-FAMILY-OMITTED`: `src/trader_domain/venue_models.py:393` and`:455` omit the typed `ContractFamily` required on every order/position by P5PLAN2322 and FVPLAN1297. Segment+symbol do not preserve this fact. Carry the explicit existing enum without guessing and add direct family preservation/type controls.

Other reviewed IDs/outcomes/codes/UserEvent/ports/grant/dependency composition has no additional concrete finding. Retained148 is143+5qualified, not fresh148; old94/426/133/56/2 and OP4two10000 remain source-qualified. Cross-book remains100valid, not10000. No tests/native/source edits were performed.

The separate eight-candidate primary audit and authoritative whole gate remain pending. This is not formal E1/Phase5 acceptance or merge approval. Preserve this report and close the finding through an additive resolution within this same batch.
