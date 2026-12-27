# XSC004 Wrapped Token Contract

The **XSC004** contract is a specialized token contract for representing tokens from another chain ("wrapped" tokens) on the Xian blockchain. This contract provides the standard token functionalities—such as transfers, approvals, and metadata management—while adding **mint** and **burn** capabilities for the purpose of wrapping or unwrapping tokens that originate from a different blockchain.

## Overview

When tokens from an external chain are deposited into a bridge or custody solution, the **XSC004** contract can “mint” corresponding wrapped tokens on the Xian blockchain. Conversely, when users want to withdraw their tokens back to the original chain, those wrapped tokens are “burned” on Xian, and the original tokens are released on the external chain.

The contract includes:

- A **minter** role (which can be assigned to either a wallet address or another contract) that controls the minting of new wrapped tokens.
- A **burn** function, enabling token holders to request an unwrap by destroying wrapped tokens on Xian and naming the external destination.
- Standard token operations (`transfer`, `approve`, `transfer_from`) for fungible tokens.
- Metadata management for storing and updating token details.

The wrapped token and bridge template can include the optional
[XSC002 account permit extension](../XSC002_account_permits/README.md).
Permits only change allowances. Mint and withdrawal rules stay in force.

As with the current XSC001 model, delegated spending allowances are expected to
live in a dedicated `approvals` hash rather than being mixed into balances.

## Contract Functions

### 1. `seed()`

Initializes the contract’s state on deployment:

- Assigns an initial token balance to the contract creator.
- Stores basic token metadata (`token_name`, `token_symbol`, `token_logo_url`, `token_logo_svg`, `token_website`, `operator`).
- Sets the `minter` variable to the contract creator.

No parameters; called once during contract deployment.

---

### 2. `change_metadata(key: str, value: Any)`

Updates the token metadata. Only the operator (stored in `metadata["operator"]`) can call this function.
After initialization, only minting and burning may update `total_supply`.
The operator cannot overwrite this value through `change_metadata`.

**Parameters:**
- `key`: The metadata key to update (e.g., `"token_name"`).
- `value`: The new value to store for that key.

---

### 3. `transfer(amount: decimal, to: str)`

Moves tokens from the caller’s balance to another address.

**Parameters:**
- `amount`: Number of tokens to transfer (must be positive).
- `to`: Address of the recipient.

---

### 4. `approve(amount: decimal, to: str)`

Allows the caller (token holder) to approve another account to transfer up to `amount` tokens on their behalf.

**Parameters:**
- `amount`: The approved number of tokens (must be non-negative).
- `to`: The account authorized to spend tokens on behalf of the caller.

---

### 5. `transfer_from(amount: decimal, to: str, main_account: str)`

Executes a transfer on behalf of `main_account`, as long as the caller has been approved via `approve(amount, to)`.

**Parameters:**
- `amount`: Number of tokens to transfer (must be positive).
- `to`: Recipient address.
- `main_account`: Address of the token holder who granted the approval.

---

### 6. `balance_of(address: str)`

Returns the balance of a given address.

**Parameters:**
- `address`: The address whose balance is being queried.

**Returns:**
- Current token balance of `address`.

---

### 7. `change_minter(new_minter: str)`

Changes the `minter` role to another address or contract. Only the current minter can call this function.

**Parameters:**
- `new_minter`: The address or contract that will become the new minter.

---

### 8. `mint(amount: decimal, to: str)`

Mints (creates) new tokens on the Xian chain, increasing the total supply. Used to “wrap” tokens when they are locked or deposited in a corresponding bridge on the original chain.

**Parameters:**
- `amount`: Number of tokens to mint (must be positive).
- `to`: Address that will receive the newly minted tokens.

**Notes:**
- Only the current minter can call this function.

---

### 9. `burn(amount: decimal, destination_chain: str, destination_address: str, memo: str = "")`

Burns (destroys) the caller’s tokens, decreasing the total supply. Used to “unwrap” tokens when returning them to the original chain. The destination fields are part of the required withdrawal signal so bridge watchers do not need to infer where the external-chain release should go.

**Parameters:**
- `amount`: Number of tokens to burn (must be positive).
- `destination_chain`: External chain identifier, such as `solana`.
- `destination_address`: Recipient address on `destination_chain`.
- `memo`: Optional bounded correlation value for the bridge request, quote, or UI flow.

**Returns:**
- `withdrawal_id`: A contract-generated id in the form `<contract>:<nonce>`. This id is also emitted in the burn event and is the recommended idempotency key for bridge watchers.

---

## Events

The contract emits the following events to the log for external tracking and auditing:

- **Transfer** (`TransferEvent` in source): Fired whenever tokens are transferred (via `transfer` or `transfer_from`).
- **Approve** (`ApproveEvent` in source): Fired whenever a token approval is set (via `approve`).
- **Mint** (`MintEvent` in source): Fired whenever new tokens are minted (via `mint`).
- **Burn** (`BurnEvent` in source): Fired whenever tokens are burned (via `burn`). The event includes `from`, `amount`, `destination_chain`, `destination_address`, `withdrawal_id`, and `memo`. Watchers should key release processing by `(contract, withdrawal_id)` and should treat `destination_chain` and `destination_address` as the canonical external routing fields.

## Usage Scenarios

1. **Initial Deployment and Seeding**  
   - The contract deployer calls `seed()` to set up the initial state, assign themselves tokens, and configure metadata.
   - The deployer is automatically the first `minter`.

2. **Wrapping Tokens**  
   - A bridge or custody solution locks tokens from the external chain.  
   - The bridge calls `mint()` on the Xian chain, creating an equivalent number of wrapped tokens in the user’s address.

3. **Transferring Wrapped Tokens**  
   - Holders of wrapped tokens can freely transfer them or use `approve/transfer_from` to participate in DeFi or other DApps on the Xian chain.

4. **Unwrapping Tokens**  
   - The holder calls `burn()` with the external chain and recipient address to destroy their wrapped tokens on Xian.  
   - The bridge on the other chain detects the burn event and releases or unlocks the original tokens to the event’s `destination_address` on `destination_chain`.
   - The bridge records the event’s `withdrawal_id` to make release processing idempotent.

## Bridge Deployment Template

`bridge_template.py` is the canonical XSC004 deployment template for bridge services that need placeholder token metadata and zero initial supply. Runtime deployments can vendor this template, but they should keep it synchronized with the standard so burn events remain interoperable.

## Contact

For questions, feedback, or technical support regarding the **XSC004 Wrapped Token Contract**, please open an issue in the official repository or reach out to the Xian project maintainers. We appreciate your interest in bringing interoperable assets to the Xian blockchain!


## Account Identifiers

Public-key account identifiers use exactly 64 lowercase hexadecimal characters.
Transfers, approvals, minting, and authority changes reject mixed-case, uppercase
or whitespace-padded 64-hex keys where those operations are supported. Named contract identifiers
remain valid; contract calls do not silently change signed arguments.
