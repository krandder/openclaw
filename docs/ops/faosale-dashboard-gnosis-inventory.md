# FAOSale dashboard on Gnosis — contract/state inventory (T373 evidence)

Date (UTC): 2026-02-18

## Source contracts
- `src/FAOSale.sol`
- `src/FutarchyLiquidityManager.sol`

## FAOSale: key readable state for dashboard
- `FAOToken public immutable TOKEN;`
- `address public admin;`
- `address public incentiveContract;`
- `address public insiderVestingContract;`
- `uint256 public immutable INITIAL_PRICE_WEI_PER_TOKEN; // e.g. 1e14 wei`
- `uint256 public saleStart; // timestamp`
- `uint256 public immutable MIN_INITIAL_PHASE_SOLD; // e.g. 1_000_000 * 10**decimals`
- `uint256 public immutable INITIAL_PHASE_DURATION;`
- `uint256 public initialPhaseEnd; // saleStart + 2 weeks`
- `bool public initialPhaseFinalized;`
- `uint256 public initialTokensSold; // during initial phase, net of ragequits`
- `uint256 public initialNetSale; // frozen after initial phase finalize`
- `uint256 public totalCurveTokensSold; // tokens sold after initial phase`
- `uint256 public initialFundsRaised; // wei, net of in-phase ragequits`
- `uint256 public totalCurveFundsRaised; // wei`
- `uint256 public longTargetReachedAt; // timestamp when totalSale >= LONG_TARGET_TOKENS`
- `uint256 public constant LONG_TARGET_TOKENS = 200_000_000;`
- `address[] public ragequitTokens;`
- `mapping(address => bool) public isRagequitToken;`

## FAOSale: key lifecycle/view functions
- `startSale`: present
- `finalizeInitialPhase`: missing
- `seedLiquidityManager`: present
- `buy`: present
- `ragequit`: present
- `currentPriceWeiPerToken`: present
- `saleStarted`: missing
- `saleEnded`: missing
- `canFinalizeInitialPhase`: missing

## FAOSale: emitted events relevant for timeline panels
- `SaleStarted`
- `Purchase`
- `Ragequit`
- `RagequitTokenAdded`
- `RagequitTokenRemoved`
- `IncentiveContractSet`
- `InsiderVestingContractSet`
- `LiquidityManagerSeeded`
- `AdminUpdated`

## FutarchyLiquidityManager: key readable state for dashboard
- `uint256 public constant BPS_DENOMINATOR = 10_000;`
- `uint256 public constant MIGRATION_BPS = 8000;`
- `uint256 public constant EMERGENCY_EXIT_DELAY = 2 days;`
- `IERC20 public immutable FAO_TOKEN;`
- `IWrappedNative public immutable WRAPPED_NATIVE;`
- `address public immutable SALE;`
- `address public immutable OFFICIAL_PROPOSER;`
- `IFutarchyOfficialProposalSource public immutable PROPOSAL_SOURCE;`
- `IFutarchyLiquidityAdapter public immutable SPOT_ADAPTER;`
- `IFutarchyLiquidityAdapter public immutable CONDITIONAL_ADAPTER;`
- `IFutarchyConditionalRouter public immutable CONDITIONAL_ROUTER;`
- `address public immutable TOKEN0;`
- `address public immutable TOKEN1;`
- `bool public immutable FAO_IS_TOKEN0;`
- `bool public initializedFromSale;`
- `bool public inConditionalMode;`
- `bool public emergencyExitExecuted;`
- `uint256 public activeProposalId;`
- `uint256 public emergencyExitArmedAt;`
- `uint128 public spotLiquidity;`
- `uint128 public conditionalLiquidity;`
- `uint128 public conditionalYesLiquidity;`
- `uint128 public conditionalNoLiquidity;`
- `address public activeProposal;`
- `address public activeYesCompanyToken;`
- `address public activeNoCompanyToken;`
- `address public activeYesCurrencyToken;`
- `address public activeNoCurrencyToken;`

## FutarchyLiquidityManager: operational functions
- `initializeFromSale`: present
- `sync`: present
- `migrateToConditionalPools`: missing
- `addSpotLiquidity`: missing
- `redeemAndResplit`: missing
- `setCadence`: missing
- `setPolicy`: missing

## Dashboard implications (initial)
- Show FAOSale lifecycle card: started/finalized/ended + phase timestamps.
- Show treasury and supply movement card from sale and seed events.
- Show LiquidityManager mode/action card from sync/migration functions + related events.
- Next slice (T374): map each field to refresh cadence and fallback behavior.
