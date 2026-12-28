"""Uniswap mainnet deployments and ABI identifiers used by the read-only pool requests."""

# Official deployment registry: https://developers.uniswap.org/deployments.json
DEPLOYMENTS = {
    "ethereum": {
        "manager": "0x000000000004444c5dc75cb358380d2e3de08a90",
        "view": "0x7ffe42c4a5deea5b0fec41c94c136cf115597227",
        "lens": "0x0000001b173c3bbf3984d417d8614e3eed34865b",
        "v3": "0x1f98431c8ad98523631ae4a59f267346ea31f984",
        "v2": "0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f",
    },
    "base": {
        "manager": "0x498581ff718922c3f8e6a244956af099b2652b2b",
        "view": "0xa3c0c9b65bad0b08107aa264b0f3db444b867a71",
        "lens": "0x0000001b173c3bbf3984d417d8614e3eed34865b",
        "v3": "0x33128a8fc17869897dce68ed026d694621f6fdfd",
        "v2": "0x8909dc15e40173ff4699343b6eb8132c65e18ec6",
    },
    "arbitrum": {
        "manager": "0x360e68faccca8ca495c1b759fd9eee466db9fb32",
        "view": "0x76fd297e2d437cd7f76d50f01afe6160f86e9990",
        "lens": "0x0000001b173c3bbf3984d417d8614e3eed34865b",
        "v3": "0x1f98431c8ad98523631ae4a59f267346ea31f984",
        "v2": "0xf1d7cc64fb4452f05c498126312ebe29f30fbcf9",
    },
    "bsc": {
        "manager": "0x28e2ea090877bf75740558f6bfb36a5ffee9e9df",
        "view": "0xd13dd3d6e93f276fafc9db9e6bb47c1180aee0c4",
        "lens": "0x0000001b173c3bbf3984d417d8614e3eed34865b",
        "v3": "0xdb1d10011ad0ff90774d0c6bb92e5c5c8b4461f7",
        "v2": "0x8909dc15e40173ff4699343b6eb8132c65e18ec6",
    },
    "avalanche": {
        "manager": "0x06380c0e0912312b5150364b9dc4542ba0dbbc85",
        "view": "0xc3c9e198c735a4b97e3e683f391ccbdd60b69286",
        "lens": "0x0000001b173c3bbf3984d417d8614e3eed34865b",
        "v3": "0x740b1c1de25031c31ff4fc9a62f554a55cdc1bad",
        "v2": "0x9e5a52f57b3038f1b8eee45f28b3c1967e22799c",
    },
}

# First four bytes of keccak256 of each function signature.
SELECTOR = {
    "getPair": "e6a43905",
    "getPool": "1698ee82",
    "getReserves": "0902f1ac",
    "balanceOf": "70a08231",
    "decimals": "313ce567",
    "liquidity": "1a686502",
    "slot0": "3850c7bd",
    "tickSpacing": "d0c93a7c",
    "latestRoundData": "feaf968c",
    "getSlot0": "c815641c",
    "getLiquidity": "fa6793d5",
    "getPoolTVL": "f95138f2",
}

# Event signatures, grouped by pool ABI.
EVENTS = {
    "v2": {
        "0x4c209b5fc8ad50758f13e2e1088ba56a560dff690a1c6fef26394f4c03821c4f": "Mint",
        "0xdccd412f0b1252819cb1fd330b93224ca42612892bb3f4f789976e6d81936496": "Burn",
        "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822": "Swap",
    },
    "v3": {
        "0x7a53080ba414158be7ec69b987b5fb7d07dee101fe85488f0853ae16239d0bde": "Mint",
        "0x0c396cd989a39f4459b5fa1aed6a9a8dcdbc45908acfd67e028cd568da98982c": "Burn",
        "0x70935338e69775456a85ddef226c395fb668b63fa0115f5f20610b388e6ca9c0": "Collect",
        "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67": "Swap",
        "0xbdbdb71d7860376ba52b25a5028beea23581364a40522f6bcfb86bb1f2dca633": "Flash",
        "0x596b573906218d3411850b26a6b437d6c4522fdb43d2d2386263f86d50b8b151": "CollectProtocol",
    },
    "v4": {
        "0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec": "ModifyLiquidity",
        "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f": "Swap",
    },
}
INITIALIZE = "0xdd466e674ea557f56295e2d0218a125ea4b4f0f6f3307b95f85e6110838d6438"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
