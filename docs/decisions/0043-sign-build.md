# 43. Have the signer attest to the build record

**Status:** Accepted

## Context

A manifest covers data and an approval covers project code. Neither attributes the reported output hashes to a signer. Nono checks local trust bundles. Readers already use OpenSSH for portable signatures.

## Decision

Sign the numbered JSON record with the project signing key before replacing outputs. Use OpenSSH namespace `exclosure-build`. Sign the UTF-8 JSON object without the `signature` field, with sorted keys, unescaped Unicode and compact separators. Include the signer's name and key ID. Check the newest record with the same key used for manifests (SIG-9, SIG-10).

## Consequences

A build may prompt for another passphrase. A signature attributes a claim and cannot prove the computation ran. Old records without either signature field are explicitly unchecked. Removing both fields also appears unsigned. Require a verified signature when relying on the result. The project alone cannot prove a newer record was never removed.
