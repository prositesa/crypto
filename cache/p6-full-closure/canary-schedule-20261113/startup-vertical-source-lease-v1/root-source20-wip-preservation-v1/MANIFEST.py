# MANIFEST of the safe box (.cache/si-design/PLAN.md 4.3, 4.9 TW1; section 5.1 law 5).
# The sha256 of every safe-box file (src/trader_safebox, tests/safebox, tests/invariants and
# deps/locks/safebox.lock; this file excepted), the kind of every frozen test file (FILE,
# INVARIANT, or PIN with its bound data), and every row of deps/locks/safebox.lock. A task that
# changes a safe-box file updates its row in the same task; changing a frozen file's kind is
# LOCKED (4.9). Checked by tests/safebox/frozen/test_boundary.py (INVARIANT).

format = 1

[[file]]
path = "deps/locks/safebox.lock"
kind = "FILE"
sha256 = "3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d"


[[file]]
path = "src/trader_safebox/__init__.py"
kind = "FILE"
sha256 = "cba52b487eeeb203bee42e007264858c4cff0a49145f61d886c85acf4254eb58"


[[file]]
path = "src/trader_safebox/codes.py"
kind = "FILE"
sha256 = "9d3b273b70cf2a89401f37eef295e55bfd21e6514e9bef1c4b031925d31b4a16"


[[file]]
path = "src/trader_safebox/data/__init__.py"
kind = "FILE"
sha256 = "8ac2be18a90a26b1e2d0430c93e99c4177541e9ab8b58fab9eea9f80c65115bc"


[[file]]
path = "src/trader_safebox/data/egress.toml"
kind = "FILE"
sha256 = "cf09c91b353bf8be029e005749b231c9a97fa753bddce25dc2a58320b2405fe1"


[[file]]
path = "src/trader_safebox/data/peers.toml"
kind = "FILE"
sha256 = "690db588526a20aeefd87435c19eb948a7ef197c8013a0cd1e020cbb9bd103f2"


[[file]]
path = "src/trader_safebox/py.typed"
kind = "FILE"
sha256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


[[file]]
path = "src/trader_safebox/si/__init__.py"
kind = "FILE"
sha256 = "c0f86c9b3d4d20358397e07a8c3da363370c08ecbd01122b3550bbeaa2cbb18a"


[[file]]
path = "src/trader_safebox/si/data/__init__.py"
kind = "FILE"
sha256 = "04ef3935d4eebf66fd6c255cf63c931e5395df8709e916c3cc7f04fbe3836c2c"


[[file]]
path = "src/trader_safebox/si/data/paths.toml"
kind = "FILE"
sha256 = "64165def8372fc406546453998c9802d300ab1c44fd2684d6162f0ac5c3f50a0"


[[file]]
path = "src/trader_safebox/wire.py"
kind = "FILE"
sha256 = "df1dc009309c55e04d442a49dac3e382d4c1072f5ec8f9fb93f5d55371ab7894"


[[file]]
path = "tests/invariants/__init__.py"
kind = "FILE"
sha256 = "d749700df510c071fc893dcaa1bf98814951246a2c6732583e27157833be216c"


[[file]]
path = "tests/invariants/pytest.ini"
kind = "FILE"
sha256 = "82da7a5c67564037d96a2192bbf476521038fa32dec3740eee99facff6464b0c"


[[file]]
path = "tests/safebox/__init__.py"
kind = "FILE"
sha256 = "5baae021b955be96976fa9965c45e55f61f1c0ef100ab192bd424b06b71ba5ad"


[[file]]
path = "tests/safebox/frozen/__init__.py"
kind = "FILE"
sha256 = "faf9d09a48ff8acba3f178510fc111cf66ca756e29a916888c9a6df23a99f2c4"


[[file]]
path = "tests/safebox/frozen/test_boundary.py"
kind = "INVARIANT"
sha256 = "1b006ea993b7548ea9cd210a13c870068a9e03d167fc87a7ba4c6bd557ac7a13"


[[file]]
path = "tests/safebox/pytest.ini"
kind = "FILE"
sha256 = "dcdd815ac1cd5f496b59e50f3e0db30cd328ff2e0d9c3b47fc377adc87220655"


[[file]]
path = "tests/safebox/samples.py"
kind = "FILE"
sha256 = "26fa3c330539e24feb301b71768090fe177e5068387819aaf3e345d99009af21"


[[file]]
path = "tests/safebox/test_wire_codec.py"
kind = "FILE"
sha256 = "43caa264b893f3a7ed8e05da6c5d4567d83483378e7bcb0739019fc9bcaa05d3"


[[file]]
path = "tests/safebox/test_wire_parity.py"
kind = "FILE"
sha256 = "9aeeb00e6eeec1e3757c36ae0d88c10b03f4852a7a464f56c9426d0b503ddee4"


[[file]]
path = "src/trader_safebox/vault/__init__.py"
kind = "FILE"
sha256 = "2a645a4bbb14be9efdc7029bc673712395a90f327d2f337ad60cf3fca0cf81f9"


[[file]]
path = "src/trader_safebox/vault/clock.py"
kind = "FILE"
sha256 = "118a167244a89537d1168e827c5fa8660c98aaa3c085076cfe65ded71ef5a6b3"


[[file]]
path = "src/trader_safebox/vault/composition.py"
kind = "FILE"
sha256 = "b0f6b910d44c6a8d5b5796dc650b8ae71f8afc3f12987b91fbe5f46dc150660a"


[[file]]
path = "src/trader_safebox/vault/entry_payload.py"
kind = "FILE"
sha256 = "3c75509f12295ed9cbcb2188573761f2afd061e417685ab9e807805c094b7975"


[[file]]
path = "src/trader_safebox/vault/envelope.py"
kind = "FILE"
sha256 = "31cb5da28df4a962281dccd72500adada346a8d7ea985ff74f48eed288b9a0ff"


[[file]]
path = "src/trader_safebox/vault/errors.py"
kind = "FILE"
sha256 = "04682c3a06df3430e6bd972f2675c2b03841574eead8e9b952c97e2593bdc2e6"


[[file]]
path = "src/trader_safebox/vault/fileformat.py"
kind = "FILE"
sha256 = "fe040d14f52f8afbd85cd132c5e23e3e328d4562505c1d83088d7250b2ca5454"


[[file]]
path = "src/trader_safebox/vault/filekeys.py"
kind = "FILE"
sha256 = "4511c89259be5d3c5bf60957a4b17f10ee88683e0e2b1a77e3bbdce6f956ae7d"


[[file]]
path = "src/trader_safebox/vault/filevault.py"
kind = "FILE"
sha256 = "92021f7a6a331d35c2fb3b743682549e26f48ab091b23b60caa21cc967e87c01"


[[file]]
path = "src/trader_safebox/vault/index_codec.py"
kind = "FILE"
sha256 = "24c47ac3aadab1de438ba984a36d4ed7cf93abf783a03df3249733d23174785e"


[[file]]
path = "src/trader_safebox/vault/memory.py"
kind = "FILE"
sha256 = "bbb5faa68b24df5c1f45dfdce89217054801f01253cfb171c8d1d1fb1d95aab3"


[[file]]
path = "src/trader_safebox/vault/scrub.py"
kind = "FILE"
sha256 = "01279e6bda285b8566031065562b89d72e8e5239f8ecdf1499b96b286788ebb3"


[[file]]
path = "src/trader_safebox/vault/secret.py"
kind = "FILE"
sha256 = "9aee3139289811eb273410699ef8c050e6f1d3d1f40e8e61ab3d8d6787cc870b"


[[file]]
path = "src/trader_safebox/vault/secret_scan.py"
kind = "FILE"
sha256 = "4349f01e4eb533c8c8638f1c76830387d7c603c3785db8ea4dd92dbc9f654134"


[[file]]
path = "src/trader_safebox/vault/subkeys.py"
kind = "FILE"
sha256 = "2ab10f57e8918f92ceed78ceb85646583120eabd0a4de6c8bb15875ce0b453bc"


[[file]]
path = "src/trader_safebox/vault/vault.py"
kind = "FILE"
sha256 = "c2f02997325d0965aceb7d4c10cf2240cd4c9b989cd6b3abdfe6c865b770e175"


[[file]]
path = "src/trader_safebox/vault/vaultkey.py"
kind = "FILE"
sha256 = "22f2c4e0937f440a5e20e496b0866a60ebc7495a1245193552618b1d2b858102"


[[file]]
path = "tests/safebox/vault/__init__.py"
kind = "FILE"
sha256 = "cf06e29e0bb128300bc33c8fe6373fac18efbd77b38523dc4202c416503169eb"


[[file]]
path = "tests/safebox/vault/conftest.py"
kind = "FILE"
sha256 = "0a643c46bf4587c8521f7e3a7d4b08ba0722efd4249b3069a7b663cd53457ef7"


[[file]]
path = "tests/safebox/vault/support.py"
kind = "FILE"
sha256 = "6e28e5fcb8791e5bccbc3a2cd9f8bd9a30a7818c9f45d3b714177b9e586e36f7"


[[file]]
path = "tests/safebox/vault/test_atomic_file_replace.py"
kind = "FILE"
sha256 = "4f9757af454d9206881289f57a364562e36275a6744d069539f6bdb878516676"


[[file]]
path = "tests/safebox/vault/test_authenticated_payload.py"
kind = "FILE"
sha256 = "5ac2a83db4028a1438f4e8b336229e935f4ad8760f5aef61eb55258c8946d6e1"


[[file]]
path = "tests/safebox/vault/test_composition.py"
kind = "FILE"
sha256 = "5f0c4d5479b1d7813cffb829db2ae25d3a983cf71307ed63afb6e1099b4419f8"


[[file]]
path = "tests/safebox/vault/test_entry_payload.py"
kind = "FILE"
sha256 = "811df09ab8b7509a66078f9afda081b593eef85d185a1f376e0a1d6793b0a74e"


[[file]]
path = "tests/safebox/vault/test_file_header.py"
kind = "FILE"
sha256 = "5253b9275741396659fdba73bb33fb02460af289be01df8a8b0698ac3c234f9f"


[[file]]
path = "tests/safebox/vault/test_file_vault_read.py"
kind = "FILE"
sha256 = "bb53af412373b2951e5be047ecd1e6bc82a918ce474323de70b1acdba056f9d2"


[[file]]
path = "tests/safebox/vault/test_held_index_auth.py"
kind = "FILE"
sha256 = "f961827086be4e47e1be35deab67c87aa2231f13b7a455a482e903cde39659fd"


[[file]]
path = "tests/safebox/vault/test_index_codec.py"
kind = "FILE"
sha256 = "34a1dd2faf0edc9404484b5f4a5b00041af59b3caaef2393bfc9c117243929c1"


[[file]]
path = "tests/safebox/vault/test_key_intake.py"
kind = "FILE"
sha256 = "bbc36b62721857b13c78b00c06972550c9d19e5e3a7a072fb8c8c6e20a012456"


[[file]]
path = "tests/safebox/vault/test_masker_floor.py"
kind = "FILE"
sha256 = "a818031cdfa3e53769b5dee358e161fabfe976b36c9fc41cf04b4fcaecce07be"


[[file]]
path = "tests/safebox/vault/test_names.py"
kind = "FILE"
sha256 = "672a3114cdadf9adccce275120d38c20edc29562788c405411d821044ba81668"


[[file]]
path = "tests/safebox/vault/test_portable_contract.py"
kind = "FILE"
sha256 = "26c8ff6da13246f7e951d1688315500048d60796eb05c5ada989bdcefe0f1381"


[[file]]
path = "tests/safebox/vault/test_scrub.py"
kind = "FILE"
sha256 = "cef83b0cd6db7c64a5a2795e36a4dcfa836252a8ed38a9cfcc6edd74ffe03da2"


[[file]]
path = "tests/safebox/vault/test_secret.py"
kind = "FILE"
sha256 = "1e99a80f5d881e93d90aae94370a7f07518ffe1b2899d77187eb216296987226"


[[file]]
path = "tests/safebox/vault/test_secret_scan.py"
kind = "FILE"
sha256 = "291572d0b0da4969177f47e9034c7e0d6545c6e845ef8baf371a0a956d1ae82a"


[[file]]
path = "tests/safebox/vault/test_shared_kat.py"
kind = "FILE"
sha256 = "b9a3e1519d8685f4ad58f90572aeaaaf329adb6c5998caebdda6b1386128c9b6"


[[file]]
path = "tests/safebox/vault/test_subkeys.py"
kind = "FILE"
sha256 = "ca169fa7bf086ac3c68d1d4c0f1b8c58b85ad8faff39eecc95cf341f6ccc2341"


[[file]]
path = "tests/safebox/vault/test_vault_contract.py"
kind = "FILE"
sha256 = "c477c0b00c655e69f08a8ba4da45b1e67177a2607f600a58dc0e2c92c2c4a715"


[[file]]
path = "tests/safebox/vault/test_vault_key.py"
kind = "FILE"
sha256 = "2d06ff983ab216a932af499fce04c7f68b1eb23cd4af2c8bf2175f7674a8aa5b"


[[file]]
path = "tests/safebox/vault/test_writer_runtime.py"
kind = "FILE"
sha256 = "792947464a4c81ed32840bd1f2aad6b31cdd40e8db2cedb2e5f1c22311a6aad1"


[[file]]
path = "tests/safebox/vault/writer_support.py"
kind = "FILE"
sha256 = "0da285118ee78327c22566b952faf6e45cb2c613bca67af2e6b715168914ea70"


[[file]]
path = "tests/safebox/vault/test_atomic_batch.py"
kind = "FILE"
sha256 = "00bc6fae03a2fd22aa3391ed33f31de98ff7ea93b5b237e4c631b865741538d6"


[[file]]
path = "src/trader_safebox/guard/shell.py"
kind = "FILE"
sha256 = "1516cc746bf4cf010f8d1c7008fabb87a9b7685586770ab554bdee5395b946c8"


[[file]]
path = "tests/safebox/guard/test_differential.py"
kind = "FILE"
sha256 = "9614c04e70a26cd7560728506112bb87bd69fe3abeed3266c4db2edcf31cb7fb"


[[file]]
path = "tests/safebox/guard/test_review_fixes.py"
kind = "FILE"
sha256 = "0cd7134c509b92779712940de2eb78cc0139dbe42242eba9890d85f3d2f73f49"


[[file]]
path = "tests/safebox/guard/test_shell.py"
kind = "FILE"
sha256 = "d1918471a40de5ec2df8a0a8149a5c242ae4c94322d0256c217bcab3c0f3b7e5"


[[file]]
path = "src/trader_safebox/approve/fingerprints.py"
kind = "FILE"
sha256 = "d106e98b01f1c76cf6103798b5c6c3e81a795e8b7778551e5cf4778f728fd5aa"


[[file]]
path = "src/trader_safebox/approve/phrase.py"
kind = "FILE"
sha256 = "1e61e5a8072ce2d4173cbc47b686c5381346788a70bf0f4ab68b1b216514d645"


[[file]]
path = "src/trader_safebox/consent/acts.py"
kind = "FILE"
sha256 = "e1f9ba8c2e58171a4d994050b6002694207f7334c4a100edbe00f5aef98d79a3"


[[file]]
path = "src/trader_safebox/consent/ceilings.py"
kind = "FILE"
sha256 = "a13f872c172674e8b32f29634193ae91c98246d36d5c811f07c91e6f4053462c"


[[file]]
path = "src/trader_safebox/consent/halt.py"
kind = "FILE"
sha256 = "f98916c86c3cf93c785b741af60956aeeb70b7a62585cdac456de241854ea14b"


[[file]]
path = "src/trader_safebox/consent/live.py"
kind = "FILE"
sha256 = "a909cc378048c785ad6fc133cd2b0737ab26ed7888b0c065acf6deb658f9f495"


[[file]]
path = "src/trader_safebox/consent/venues.py"
kind = "FILE"
sha256 = "7331c322d751f96a1773555d959c95f16a353899d8a31ca014e847a028083c5a"


[[file]]
path = "src/trader_safebox/data/numbers.default.json"
kind = "FILE"
sha256 = "d033dca9bf3384f53795f71c6ace3720afa49b23d8f1db2467064a823315e4ac"


[[file]]
path = "src/trader_safebox/mail/__init__.py"
kind = "FILE"
sha256 = "e9c4c5c4584ba0eadf18cba9e657eb5c473b3ac50eefff674bc674be35df3689"


[[file]]
path = "src/trader_safebox/mail/budget.py"
kind = "FILE"
sha256 = "e99ea37f881b2124e71cd39b0623bde34e9b690da336f1a2b8bb7a9027051d90"


[[file]]
path = "src/trader_safebox/mail/data/__init__.py"
kind = "FILE"
sha256 = "f1afbe48ec06804b55d2543735344e2c19d3a6743880743c71e22db161fc21bc"


[[file]]
path = "src/trader_safebox/mail/data/templates.toml"
kind = "FILE"
sha256 = "74476baa0797da59d6526cb2e36397345bf419722f246f15730497693c55799b"


[[file]]
path = "src/trader_safebox/mail/identity.py"
kind = "FILE"
sha256 = "7bc9271741165a60e4cdc57eb31f5a978425fec4c5db973a54ffc13b8201677f"


[[file]]
path = "src/trader_safebox/mail/queue.py"
kind = "FILE"
sha256 = "85a6bc66f337ed1e48c04294d9a9cb45363a0a5b7b059af8cf0113360c4b0dc5"


[[file]]
path = "src/trader_safebox/mail/sanitize.py"
kind = "FILE"
sha256 = "3b847e8e0672529c8c80a119c999bc73952de99b5fc175b5cf896c6832df693d"


[[file]]
path = "src/trader_safebox/mail/smtp.py"
kind = "FILE"
sha256 = "f0180d511776d05bcd0419a4e733d9863644327313398de92d7a473ac9ae399b"


[[file]]
path = "src/trader_safebox/mail/templates.py"
kind = "FILE"
sha256 = "2484fcdb1548f10801d033abc520c3fd808cf960a5ad062e94d0c88ff162feaa"


[[file]]
path = "tests/safebox/consent/__init__.py"
kind = "FILE"
sha256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


[[file]]
path = "tests/safebox/consent/support.py"
kind = "FILE"
sha256 = "d3f489109c41a25ea060f8466fe3c49ff44fa2aa8131924b4afb759d2da58529"


[[file]]
path = "tests/safebox/consent/test_acts.py"
kind = "FILE"
sha256 = "e4b5076ac5a11951a7a48d95c64024653297456123af170119081609f96f5d09"


[[file]]
path = "tests/safebox/consent/test_ceilings_consent.py"
kind = "FILE"
sha256 = "a6ea71dcc2c821538545ae3535df0d059c85cb0184bff5e7f979924aca59206c"


[[file]]
path = "tests/safebox/consent/test_consent_review.py"
kind = "FILE"
sha256 = "e796fa526384476e1aba14017c844ef5b30ae3cf04b7151ad21cb6cf7882006b"


[[file]]
path = "tests/safebox/consent/test_mail.py"
kind = "FILE"
sha256 = "ab38d68e70dc55b1cda85907a29f1786275ad1792c2079a948bbda2991561596"


[[file]]
path = "tests/safebox/consent/test_sbx_si7.py"
kind = "FILE"
sha256 = "19fcb058f412c311ff7e749bc380eb6ca1aa204932c11ed5d853434d6b43983c"


[[file]]
path = "tests/safebox/frozen/test_mail_templates.py"
kind = "INVARIANT"
sha256 = "a356091d7f80bb61aeeeeac5f55d8cc024b7df522a7ed855fe295a46681ac5b9"


[[file]]
path = "src/trader_safebox/data/allowlist/kraken.json"
kind = "FILE"
sha256 = "e5b588ce063db64ee41f7f237e53f7e22cfe799cd5100d3982eb597830eda511"


[[file]]
path = "src/trader_safebox/data/ceilings.default.json"
kind = "FILE"
sha256 = "0e2fe27da1bb8d23aabb6bfccff43f3d5732973c985e8deaf1fe170fcfdacd36"


[[file]]
path = "src/trader_safebox/data/ladders.json"
kind = "FILE"
sha256 = "808139701e549f66a06d42744317236dc39d9d781c181ab7ead6284edd5d5041"


[[file]]
path = "src/trader_safebox/guard/__init__.py"
kind = "FILE"
sha256 = "8a9db6a22ff1a478714d16ea48e6ebb5d3a717ae02b4ebd9101932cec74e075a"


[[file]]
path = "src/trader_safebox/guard/accounting.py"
kind = "FILE"
sha256 = "2c1760feb858f3047e963622aa01386cdae1aca5150aefe94dfe015a46663c77"


[[file]]
path = "src/trader_safebox/guard/cover.py"
kind = "FILE"
sha256 = "cc518572550447e7aeb7291bd6b4c20e242a7fe79a322b03271dfe1cba31d7d1"


[[file]]
path = "src/trader_safebox/guard/latches.py"
kind = "FILE"
sha256 = "4fd66afd8a6141ff3d97ee26c27bad37e6ff5e6dd7525917b598afd291959fe8"


[[file]]
path = "src/trader_safebox/guard/money.py"
kind = "FILE"
sha256 = "ab3342ca7001047fe9ebe19d92af2ead4d201e45bddf4797d08584170567934b"


[[file]]
path = "src/trader_safebox/guard/nav.py"
kind = "FILE"
sha256 = "7819d6b77bec0ff695bd24a6954cf0724c1c9cc24188e088b41fc0e61222e27b"


[[file]]
path = "src/trader_safebox/guard/rules.py"
kind = "FILE"
sha256 = "bcc027421376a3a164aadd19efa6f99eec039cadd8dc5011887ca7532a0e0c7c"


[[file]]
path = "src/trader_safebox/guard/staleness.py"
kind = "FILE"
sha256 = "6f82df765461f794448aafe43931ec944d8ace06615f2dfcc555bf747da01052"


[[file]]
path = "src/trader_safebox/guard/steps.py"
kind = "FILE"
sha256 = "fadaa0cdacfe428aa1ed095904e77d0b99e69ed012e3758f60f4813dbc472226"


[[file]]
path = "tests/safebox/frozen/test_guard_properties.py"
kind = "INVARIANT"
sha256 = "75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9"


[[file]]
path = "tests/safebox/guard_support.py"
kind = "FILE"
sha256 = "f74ea8e9ff63d50ffdc7d926d21a8f76b23e179ce84ba562936d0c1859aa2799"


[[file]]
path = "tests/safebox/test_guard_rules.py"
kind = "FILE"
sha256 = "a3000de6dc508d426a899418904ae63c298dcfeb4dd3bf869ae43d7087f26a1a"

# P4 INDEP-02: independently owned pure guard fixture.


[[file]]
path = "tests/invariants/fakes/__init__.py"
kind = "FILE"
sha256 = "87848b58b887583d95112ca4e94efa024b7f8f50328fb380bd3e59fcb1338be4"


[[file]]
path = "tests/invariants/fakes/fake_guard.py"
kind = "INVARIANT"
sha256 = "f74ac2bd77964412c6139d9b9e66105127bf263fa9fd604ac90d92b9b1e6263c"

# Regular package marker for the static allowlist data.


[[file]]
path = "src/trader_safebox/data/allowlist/__init__.py"
kind = "FILE"
sha256 = "c6d93a828d0d68916c68411278111e900adbfee4b8dc3795265779a35b7e55a1"

# P6 SI6A pure protocol and immutable spawn-profile preparation.


[[file]]
path = "src/trader_safebox/attestd/__init__.py"
kind = "FILE"
sha256 = "0ded104948e62d976ddc81f73deaafe386bec75394fcf2c56294ad6cc2035117"


[[file]]
path = "src/trader_safebox/attestd/protocol.py"
kind = "FILE"
sha256 = "3ff02852e0a1b3566cded68cea31fc8ebaf003d6516569d4aa687fe43a2af697"


[[file]]
path = "src/trader_safebox/attestd/spawn_profile.py"
kind = "FILE"
sha256 = "0f472e3162eff78fa70d416bd4bf98d8d71beb231773a44ac394b61d8a45e956"


[[file]]
path = "src/trader_safebox/attestd/data/__init__.py"
kind = "FILE"
sha256 = "6c23a62a0bbc33c8d15d4b6e507c6aa0df6b8827cded12f50a17fa65281ae03a"


[[file]]
path = "src/trader_safebox/attestd/data/deciders.toml"
kind = "FILE"
sha256 = "2a1aa0e138e839eb52856717dd4fa5774e5dd561755e700360b61e6405cbff58"


[[file]]
path = "tests/safebox/attestd/__init__.py"
kind = "FILE"
sha256 = "d00f10452e526310d5b0f7ac3e51cc0466fddde45a682a77835e57afa9dac2f7"


[[file]]
path = "tests/safebox/attestd/test_protocol.py"
kind = "FILE"
sha256 = "34dd198ea5c1c91bfa166c29090c719a579c37f943ef9d793675216046f5fab0"


[[file]]
path = "tests/safebox/attestd/test_spawn_profile.py"
kind = "FILE"
sha256 = "3d5e2f97bef884f1e77bdcc9beeb5ba34ff768e9781d47af879d283f0c6d5d94"


[[file]]
path = "src/trader_safebox/attestd/server.py"
kind = "FILE"
sha256 = "a0f6378aebb9c479a9d6c0dfe977d37d73efa78a841906ae2bf685228d62482a"


[[file]]
path = "src/trader_safebox/attestd/slots.py"
kind = "FILE"
sha256 = "d9c1f585d8fc2f206ba5d9ac1f98306af9ec941c261b4f7a0eb1e2c9c01c9252"


[[file]]
path = "tests/safebox/attestd/test_server.py"
kind = "FILE"
sha256 = "383ac2368a6b8d31284c6ce72d74b4135d15f92e8df2138d2cda2ecc8aa02855"


[[file]]
path = "tests/safebox/attestd/test_slots.py"
kind = "FILE"
sha256 = "630365f91de2fb13e5f9805a5265d7bcd694631ec3b57976898a8d30c8f3565f"


[[file]]
path = "src/trader_safebox/attestd/tool_watch.py"
kind = "FILE"
sha256 = "00c3814ad320514a73106a1f6e68bad9dd8c092a1ddef90ef00cd188d7b6333b"


[[file]]
path = "tests/safebox/attestd/test_tool_watch.py"
kind = "FILE"
sha256 = "4d7814f4cc7cafa773476e91493ca7ea3826e93be35e4a05f2f27c0267ba203a"


[[file]]
path = "src/trader_safebox/attestd/call_fault_execution.py"
kind = "FILE"
sha256 = "b9391aa0894043970cf7096aa7dc80c422c9bf03e2fc9feb4c53f59db8ea440f"


[[file]]
path = "tests/safebox/attestd/test_call_fault.py"
kind = "FILE"
sha256 = "146de8e7e0fcce6b45f2d31ca88969c8268668c25a7f0ba7cc7484af8d2545aa"


[[file]]
path = "src/trader_safebox/fsio.py"
kind = "FILE"
sha256 = "8fdecaec4de8eba6573ebb2a96b181f94b9421cdaafea1092970ceb75265cbf4"


[[file]]
path = "tests/safebox/frozen/test_fsio.py"
kind = "INVARIANT"
sha256 = "1287de046d506c9a8b78c14050743ef51cf6b5c965d957c390cb1a1b20cedd45"

# SI2 retained allowlist and canonical builders; original entries remain byte-exact.


[[file]]
path = "src/trader_safebox/data/allowlist/binance.json"
kind = "FILE"
sha256 = "3cc3059f5d371ba0426775998040852736310d657ad3e7f1a22f395135d0db7b"


[[file]]
path = "src/trader_safebox/data/allowlist/bybit.json"
kind = "FILE"
sha256 = "32894c681cc72a21b58c8448fbe4880bb053d1a3fdf8243d32375868db39ab49"


[[file]]
path = "src/trader_safebox/data/allowlist/okx.json"
kind = "FILE"
sha256 = "01e463789ff64bfa26cfd1dc0e80de867cabf8f068ee251e4381e882ab3c517d"


[[file]]
path = "src/trader_safebox/venues/__init__.py"
kind = "FILE"
sha256 = "0159fe7fe559646c94c31423be61649e1cd9ef74c5f80a8d763edb1d36bdcc1d"


[[file]]
path = "src/trader_safebox/venues/binance.py"
kind = "FILE"
sha256 = "f99fdce73580431b09f79763e03dfd7a09242c746f1c0794481d3e403ad52ee5"


[[file]]
path = "src/trader_safebox/venues/bybit.py"
kind = "FILE"
sha256 = "2646d5509dc9c381afcc187ce56ac9a9bc1834ecf1feff147a696e8e54478727"


[[file]]
path = "src/trader_safebox/venues/common.py"
kind = "FILE"
sha256 = "619f9521da7c83da8b938966be4f5d541ebb6fca6b7506b03a5ebb3ecb923ebd"


[[file]]
path = "src/trader_safebox/venues/kraken.py"
kind = "FILE"
sha256 = "8a4527968917cca13088f54efcd5043b6ed72bf6296c7230b81b70ba56800cc4"


[[file]]
path = "src/trader_safebox/venues/okx.py"
kind = "FILE"
sha256 = "70330a314e3cd19c4bc2803f12cda9fab2ee5a8132a031090e8b60308ac0c760"


[[file]]
path = "tests/safebox/allowlist_samples.py"
kind = "FILE"
sha256 = "e48ebe277786a059c95b2345ee022dc6ac5bfd0aad8500317adbf67e06354671"


[[file]]
path = "tests/safebox/frozen/test_allowlist_pins_binance.py"
kind = "PIN"
sha256 = "9353b25fc4a9d5c9c40a4b4b3eee52158200d009ade977c74ba09f74aa442085"
bound = "src/trader_safebox/data/allowlist/binance.json"


[[file]]
path = "tests/safebox/frozen/test_allowlist_pins_bybit.py"
kind = "PIN"
sha256 = "5af3e47148c34c6e82a7f6bedb04ab2e64e9d290cd723bd1eb52e68345654423"
bound = "src/trader_safebox/data/allowlist/bybit.json"


[[file]]
path = "tests/safebox/frozen/test_allowlist_pins_kraken.py"
kind = "PIN"
sha256 = "ca7db5effe2c5699cee3dc216238530cac14271ff679cd59c5f2fadc7a981bd7"
bound = "src/trader_safebox/data/allowlist/kraken.json"


[[file]]
path = "tests/safebox/frozen/test_allowlist_pins_okx.py"
kind = "PIN"
sha256 = "8dd36efdaf3d1e55fa0bfa9fec0e9dd847234308e9fdba2290d752013a3bd0cd"
bound = "src/trader_safebox/data/allowlist/okx.json"


[[file]]
path = "tests/safebox/frozen/test_deny_pins.py"
kind = "INVARIANT"
sha256 = "d0bac3f9859fc45a36b541989e99c50d27055930467af81628aa03c2d3c6a07f"


[[file]]
path = "tests/safebox/frozen/test_gate_properties.py"
kind = "INVARIANT"
sha256 = "f40c94ef8e65f81ddc1af6556e14350b3aed804c749f3d60c0bf0267a3c96a9b"


[[file]]
path = "tests/safebox/test_request_builders.py"
kind = "FILE"
sha256 = "a9e3838ad9dbe949f09c02bf2d3c78d62873dc3d7da6227cbab15282b541831e"


[[file]]
path = "src/trader_safebox/vault/keys.py"
kind = "FILE"
sha256 = "331a917c463106e9e25d736a8f6cfc86eba2286be64d9ed57f07d35f5c2a4a86"


[[file]]
path = "src/trader_safebox/sign/binance.py"
kind = "FILE"
sha256 = "f02b76426fef4bd085de79c0cdb22cac7db96c540e71718810393ffa31b4cb5f"


[[file]]
path = "src/trader_safebox/sign/bybit.py"
kind = "FILE"
sha256 = "d0b4e30a83ac0f3a38c9a156cc71ea84cb5cdc23f214435b3643a2966481276c"


[[file]]
path = "src/trader_safebox/sign/kraken.py"
kind = "FILE"
sha256 = "8aaead1490284906e8e8f97795b685f67d95439532c8b95c4d5f16da451fcfeb"


[[file]]
path = "src/trader_safebox/sign/okx.py"
kind = "FILE"
sha256 = "55355b559253847007e0ca007d1fa00a7acc60b37f100ccf95e6664cd7937794"


[[file]]
path = "src/trader_safebox/sign/wsauth.py"
kind = "FILE"
sha256 = "af28040853f49a6bc3bac36a0f305e1271dadb46489d323c38ecb9f2bc4f8119"


[[file]]
path = "src/trader_safebox/sign/__init__.py"
kind = "FILE"
sha256 = "145d0bbcf3f37a95a5a090edf00c120a4c2b42e8fa79588ccf30f77aa9392eba"


[[file]]
path = "tests/safebox/vault/test_keys.py"
kind = "FILE"
sha256 = "9853dea127c6a7ba9f6f0f059690c66aff384b3dd437d18dbb26714dfa7a43d2"


[[file]]
path = "tests/safebox/sign/test_binance.py"
kind = "FILE"
sha256 = "ac5bf2f6a6ff27e6a289f2b7a351cac1326646975cfe265287a438c08d7847e8"


[[file]]
path = "tests/safebox/sign/test_bybit.py"
kind = "FILE"
sha256 = "90d079e825eee75613ffb8024eeedff529df53083a967c2c32758154b16c0a5d"


[[file]]
path = "tests/safebox/sign/test_custody.py"
kind = "FILE"
sha256 = "251f0175182c625cbcf1457d49cd86c39db7416856900f8c6ad0f7ae859d1313"


[[file]]
path = "tests/safebox/sign/test_kraken.py"
kind = "FILE"
sha256 = "9ab29aeea59c27d2cff79fe3642b61c3dd1c0918d02a140c317b033922db33f2"


[[file]]
path = "tests/safebox/sign/test_okx.py"
kind = "FILE"
sha256 = "b0667ea888e56262941940e85e47ef04553a260ad48ef3cc10289f37dca1559d"


[[file]]
path = "tests/safebox/sign/test_wsauth.py"
kind = "FILE"
sha256 = "ee2ce4d359ac8855f2124df500c5a9a6cc35488810913a126e7ce0c990bdbd4d"


[[file]]
path = "tests/safebox/sign/__init__.py"
kind = "FILE"
sha256 = "9d0f5e7129a610ab70df11b2b290d42c3a398d04531d389644b8a0308ca446af"


[[file]]
path = "tests/safebox/test_deny_entry_casefold.py"
kind = "FILE"
sha256 = "99171eea4c0188e468f0935afaac7232c7fdcd758e0cdff11f7732dc4fe31944"


[[file]]
path = "src/trader_safebox/gate/__init__.py"
kind = "FILE"
sha256 = "9d7aa68d2b94bd371474b1314b849f0270172101bc56acd670ae87e43942e4eb"


[[file]]
path = "src/trader_safebox/gate/admission.py"
kind = "FILE"
sha256 = "0d1b1b087d97a09b8c789b58dd370f2a01d74a3572806336b42a6b169b2320ef"


[[file]]
path = "src/trader_safebox/gate/conn.py"
kind = "FILE"
sha256 = "68c64c65c618c08c3341880f423d4e9018fd2efe328aa7922e59a646cbd23d5b"


[[file]]
path = "src/trader_safebox/gate/peers.py"
kind = "FILE"
sha256 = "e80d3a7fffa401ad8ed2947a893608b09170610e8cef2e9367a7c7dc0785816d"


[[file]]
path = "tests/safebox/gate/__init__.py"
kind = "FILE"
sha256 = "2fc5672b8e1b01de65ef5af264218905d4240b44e6dd7ea11b5093798031284b"


[[file]]
path = "tests/safebox/gate/test_admission.py"
kind = "FILE"
sha256 = "391764dad3c7b93b8064c219d2c099fe86a1280812cb9fee5e8ab4ec2212cbf0"


[[file]]
path = "tests/safebox/gate/test_conn.py"
kind = "FILE"
sha256 = "7f2b5e499a6b2c8db355b42be4ad7d9f0a918f1ab49949aa1e421b8f53f783f8"


[[file]]
path = "tests/safebox/gate/test_peers.py"
kind = "FILE"
sha256 = "68c78bc2d8b9bf5d3cf6a0ff160917cd94d140f86747cd3375431d00920bec65"


[[file]]
path = "src/trader_safebox/vault/intake.py"
kind = "FILE"
sha256 = "18011d0682ca8841d653e0c0b9b4e1c83f3afe67627584cf88f19e80b67a8cf4"


[[file]]
path = "tests/safebox/vault/test_intake.py"
kind = "FILE"
sha256 = "41a87eccef3d96856530b0fc418816b4f3a296768ed8113bc7aec8eb171e9c83"


[[file]]
path = "src/trader_safebox/approve/__init__.py"
kind = "FILE"
sha256 = "67c8ae9254db0d1587e4564f8c44e003c4aa2882b8c4d455093b880a6934d491"


[[file]]
path = "src/trader_safebox/approve/keys.py"
kind = "FILE"
sha256 = "c825ac907a9d1d259169dddbbee285e06f3d7b85130e995ec50341fd6777a0e4"


[[file]]
path = "tests/safebox/vault/test_approval_keys.py"
kind = "FILE"
sha256 = "672cb22afe14acbcaa4d1ca3bf0a43e995da83db20b434fb49aeb13c658d9a54"


[[file]]
path = "src/trader_safebox/gate/clock.py"
kind = "FILE"
sha256 = "fd0b3b70102ef4e521a0a97e66aff319060027756c64066a9c8b5094d6ac68ad"


[[file]]
path = "src/trader_safebox/gate/journal.py"
kind = "FILE"
sha256 = "c807a8c03d551460be68cc5b2227b7953ad36c2079f565f2d1b7bc234596d723"


[[file]]
path = "src/trader_safebox/gate/rootsock.py"
kind = "FILE"
sha256 = "cf9fc3a6eb70623e1ab8534fff558d58f3177c37ed1582289e154d8d6be6e08b"


[[file]]
path = "src/trader_safebox/gate/server.py"
kind = "FILE"
sha256 = "1ee8883554a6d219d9b9b519aee55bf84161efe1ccfeba544c53dd2e4fb1a821"


[[file]]
path = "src/trader_safebox/gate/weight.py"
kind = "FILE"
sha256 = "82066ca9ff834f40eb60df118266eaac512cd14745402dd13ff7f00792dd1487"


[[file]]
path = "src/trader_safebox/ledger.py"
kind = "FILE"
sha256 = "77581af382992f9c49a090c26f93446ac83ba3134e996cc54f2ffb1587ac7ef7"


[[file]]
path = "src/trader_safebox/sbx.py"
kind = "FILE"
sha256 = "2ec8a2a99f93dd4d95c56064a46440839c7eaaaf2248c6c6d76f88ab8f1ad6e7"


[[file]]
path = "src/trader_safebox/selftest.py"
kind = "FILE"
sha256 = "aebce485e1a6a6d71131837a53054315eb691c9ac6c65be94b5a242db3a47eb5"


[[file]]
path = "tests/safebox/gate/fakes.py"
kind = "FILE"
sha256 = "ebc40a082dd2d3bd2c3f5ac26f9fa066733168a41cb1571074d3652a4133510f"


[[file]]
path = "tests/safebox/gate/test_clock.py"
kind = "FILE"
sha256 = "b230e2b1bd069de0d5ded64297fd68480e22e96a5a7aab113e32f0ef8679ebf9"


[[file]]
path = "tests/safebox/gate/test_framing.py"
kind = "FILE"
sha256 = "4306bde08fcade6f0f9a377a51967bfebdfa697e78391e084dbeb099223cd690"


[[file]]
path = "tests/safebox/gate/test_gate_write.py"
kind = "FILE"
sha256 = "2eb23a31e0d91f9b935840d4b5bee72e6595e4f72e0fd45a4e63a3938a41386a"


[[file]]
path = "tests/safebox/gate/test_journal.py"
kind = "FILE"
sha256 = "b38493715e61bfa2de74d47fb1a810a3002aa3a3e3075ce4bcabcd7f134185ac"


[[file]]
path = "tests/safebox/gate/test_ledger_sbx.py"
kind = "FILE"
sha256 = "ac7ef9aaba7321ee4dc2613bf4939b6a2838664d99cd090b476deeeee6455457"


[[file]]
path = "tests/safebox/gate/test_server.py"
kind = "FILE"
sha256 = "a9d08d9e8e4d76e9377fcb0c007cdee1c0defc0684f99c84d070f520322b5985"


[[file]]
path = "tests/safebox/gate/test_weight.py"
kind = "FILE"
sha256 = "838d8e61b96b67a1bd21f2092b115b965305813b83cef7a72c7f4538f0ad9d2a"


[[file]]
path = "src/trader_safebox/gate/http.py"
kind = "FILE"
sha256 = "d2fc385f2a1acf50f8d443e8b41d82aa0fffa48aa76879a4dd08b4179f9de65c"


[[file]]
path = "src/trader_safebox/gate/senders.py"
kind = "FILE"
sha256 = "bcfae2136e702f20fd36cde35555a6d2aae1cdbd50c8145c0e5216e2600d20af"


[[file]]
path = "src/trader_safebox/gate/listenkey.py"
kind = "FILE"
sha256 = "a2ca4421e1e4963ad2cc81047e69961296c45543a9278574d15060afaafb0144"


[[file]]
path = "src/trader_safebox/gate/relay.py"
kind = "FILE"
sha256 = "04cdeabef6d71c2681499ebc651ba5e27849f3b2c2f316b9136f39918df992f1"


[[file]]
path = "src/trader_safebox/gate/websock.py"
kind = "FILE"
sha256 = "c75e071012ef83ca35a9c29e674b5ae471c9fa6cbfe7923a8090b746375bc633"


[[file]]
path = "tests/safebox/gate/loopback.py"
kind = "FILE"
sha256 = "4aad05fbb543c777c4e17637b183e925cbe663e3c38abc36372f29715e204c87"


[[file]]
path = "tests/safebox/gate/test_http.py"
kind = "FILE"
sha256 = "59931b439c9963731c2a2e5ba0bf4f48ba5ff48446338eb8b0fc99b4d8b7f71e"


[[file]]
path = "tests/safebox/gate/test_senders.py"
kind = "FILE"
sha256 = "bfde4b711ce109a14182ac74965b7472b094c9f127c3d5ebcf694ace3e3d4563"


[[file]]
path = "tests/safebox/gate/test_listenkey.py"
kind = "FILE"
sha256 = "3f9850c73e6b85c88d08e7f0493f09e807d8d1b5c5c327142820f2497d7ffe7d"


[[file]]
path = "tests/safebox/gate/test_websock.py"
kind = "FILE"
sha256 = "05e47293ad820ce3a76a3b09fea30fa2024f9ba30febc9fa34481a963c932877"


[[file]]
path = "tests/safebox/gate/test_relay.py"
kind = "FILE"
sha256 = "7c887686f59c07e9ce77b068a6ecae18fdbc64a84f70962892b14fac4c97af1b"


[[file]]
path = "src/trader_safebox/gate/bench.py"
kind = "FILE"
sha256 = "8c9821d1f59f39a925cc76aa32a1e379088aed0af6bcc03bc64ceb0c1050ae5b"


[[file]]
path = "src/trader_safebox/gate/decoder.py"
kind = "FILE"
sha256 = "a118057e79491e434803c31f71162982aae751ae91b763ba3f91fc808e537bda"


[[file]]
path = "src/trader_safebox/gate/peerauth.py"
kind = "FILE"
sha256 = "6cf092f7e4fa00f03f5d60c9562a5c2224ab1018f530714f838e9d46e6056d11"


[[file]]
path = "src/trader_safebox/gate/portal.py"
kind = "FILE"
sha256 = "a16112056f6442991b7bf683a74411e3b74d62bd6f1ed224c0e52d432a051edf"


[[file]]
path = "src/trader_safebox/gate/stops.py"
kind = "FILE"
sha256 = "6a0575017b17d8f396f245dc924e389a683c2ec438347eb15c27ece80ea35912"


[[file]]
path = "src/trader_safebox/gate/timeprobe.py"
kind = "FILE"
sha256 = "3c1205f97c9f81fec56fb9ea0805bd6748416944c4b1e7aa6a55af89aedf6fe9"


[[file]]
path = "src/trader_safebox/gate/verbs.py"
kind = "FILE"
sha256 = "151fe9cf714cfc7e0245c395d63cea985569ab2e4cf6eea7176e24b5c996103c"


[[file]]
path = "src/trader_safebox/gate/web.py"
kind = "FILE"
sha256 = "82fb239e3821cd05f3cc87321f9625bdc36a826f61647978ed4fa4a9371d2ff4"


[[file]]
path = "tests/safebox/gate/killchild.py"
kind = "FILE"
sha256 = "f049b076b490c249295da926bb615aa8a06ce9441fcaf45a9fa2d8ee9bd4b681"


[[file]]
path = "tests/safebox/gate/test_si5c_system.py"
kind = "FILE"
sha256 = "3b5627d017beeb0f371fae00f17808072c1c7a84fbdda2085517fe4fc30a7a84"


[[file]]
path = "tests/safebox/gate/test_verbs.py"
kind = "FILE"
sha256 = "790239ea48de91445f965e8c10e7daab3ed9bbf3e542ec43a0ed0619ad8cc891"


[[file]]
path = "tests/safebox/gate/test_web_pins_leaf.py"
kind = "FILE"
sha256 = "7fb8dda9c4fffb932d9f0bbb59f2fd3e09cc88da49b773282c1bba2cfa874dcf"


[[file]]
path = "tests/safebox/gate/wirepeer.py"
kind = "FILE"
sha256 = "80b7c0a44032030b26b1b1013f5386054341a4dbc9f0171547c8b293e8d0162f"


[[file]]
path = "src/trader_safebox/gate/venueio.py"
kind = "FILE"
sha256 = "6011ef14c2c86c873e86c5a902238b623eaf8302120fed01fb2871821c4dd054"


[[file]]
path = "src/trader_safebox/guard/market.py"
kind = "FILE"
sha256 = "203558ffa6aaf80144660bca4789f843c488c6e750187a745100da878705414f"


[[file]]
path = "src/trader_safebox/guard/funding.py"
kind = "FILE"
sha256 = "4714ac4d250d1ffe621d5573b02308a5fe4a0730fe05a717b2f97313a4b49dc7"


[[file]]
path = "src/trader_safebox/guard/leverage.py"
kind = "FILE"
sha256 = "d7f8c530eb0d6a51a94da71862e6a57ce9d95418b28bcd7608ccf8fbdfd6ca6e"


[[file]]
path = "src/trader_safebox/guard/backstops.py"
kind = "FILE"
sha256 = "8d7872338f4844a91ca41049e545f5e859232755f150313485d7d4f6f6276dd7"


[[file]]
path = "src/trader_safebox/guard/canary.py"
kind = "FILE"
sha256 = "4402ec58309e67bf8df5abc00ff8278ba4e8d052af207779c7c20dd1592a8fea"


[[file]]
path = "src/trader_safebox/guard/view.py"
kind = "FILE"
sha256 = "60dd4e9ea6d8bfa2ac087117373237ddf924c17824a89c6ee992b1edcc29ff65"


[[file]]
path = "src/trader_safebox/guard/facts.py"
kind = "FILE"
sha256 = "d699e0a1b6875eb3602d7cc980a8bf9af910518cbae05405687b68865bfaa877"


[[file]]
path = "src/trader_safebox/consent/__init__.py"
kind = "FILE"
sha256 = "223a714c8a2c78174b05fdf1ef2e3f4affaa5b53f8c13b8416100fc083953d17"


[[file]]
path = "src/trader_safebox/consent/permissions.py"
kind = "FILE"
sha256 = "412b675d347e9b9eb82ff88772cdd197284fbd79af2704371dfdddf9a8c9a4b0"


[[file]]
path = "tests/safebox/guard/__init__.py"
kind = "FILE"
sha256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


[[file]]
path = "tests/safebox/guard/fakes.py"
kind = "FILE"
sha256 = "e51ccd7044134b8a9e1517f81a0002e673bc65394487af85ddcab70471c171fd"


[[file]]
path = "tests/safebox/guard/support.py"
kind = "FILE"
sha256 = "c0de8c3d871546c27b19efe18c7c9084bcb0fa66234e4153e5729df00475cf05"


[[file]]
path = "tests/safebox/guard/test_permissions.py"
kind = "FILE"
sha256 = "672b5717921da4c8400c82ad3ead83dfba3f07fee1be8ae69761feca8b2a44b2"


[[file]]
path = "tests/safebox/guard/test_backstops.py"
kind = "FILE"
sha256 = "f5acb45c9ab5079f70b66c1088c520d9f954f6e5381f9afb52570358f920f8f2"


[[file]]
path = "tests/safebox/guard/test_market_funding.py"
kind = "FILE"
sha256 = "60e6d7336c8c918613cf909cdbb74c1e6b900b5541abd77f9e3a13503d04152b"


[[file]]
path = "tests/safebox/guard/test_leverage_canary.py"
kind = "FILE"
sha256 = "43fa96b3623926e98ddf074a284250b6cc650dacbf5a6cadc543d7f9c8cb8751"


[[file]]
path = "tests/safebox/guard/test_view_facts.py"
kind = "FILE"
sha256 = "73dc23a5952be2ae65c6a715198aed89aff4bfb3f498d291678a63977a386589"


[[file]]
path = "src/trader_safebox/attestd/answer.py"
kind = "FILE"
sha256 = "312c3d865dac238956496d533103e1942d4d06702171bc23f97c99c1282c0e8f"


[[file]]
path = "src/trader_safebox/attestd/drain.py"
kind = "FILE"
sha256 = "8804318830069732ad76b92ae7ce205de2cad0cb23bf68693bea2c78099e7727"


[[file]]
path = "src/trader_safebox/attestd/output.py"
kind = "FILE"
sha256 = "c9a99ab4611e6469370a4efeb3b0d052f532a7736a72733d9cb598465030228f"


[[file]]
path = "src/trader_safebox/attestd/render.py"
kind = "FILE"
sha256 = "e8ec055d0cb6f58500c829d6de4b17bd151ab5e200b46843bd4a7798d09b7af8"


[[file]]
path = "src/trader_safebox/attestd/reply.py"
kind = "FILE"
sha256 = "813a98405c335309272dd3e2617eb35059bc0ed171209ca39761f1ff09ab6e08"


[[file]]
path = "tests/safebox/attestd/test_answer.py"
kind = "FILE"
sha256 = "613b206eecc3036cf826a5084b7639366b06424bda2eb46a1b435238aa4dd99a"


[[file]]
path = "tests/safebox/attestd/test_drain.py"
kind = "FILE"
sha256 = "59f543d94a8f984777f469b1d395565ca22b41f7a9727f4955350aa3e352aa64"


[[file]]
path = "tests/safebox/attestd/test_output.py"
kind = "FILE"
sha256 = "dcf4b0b4ee56b01b9f5ebaef2ffaffbb7b910e7ddcde0954dee2833dd9d31473"


[[file]]
path = "tests/safebox/attestd/test_render.py"
kind = "FILE"
sha256 = "021bb14c8cd421a0f3c6b9d46d0c7fe48632ad5d5698e832b351d5548f630b0c"


[[file]]
path = "tests/safebox/attestd/test_reply.py"
kind = "FILE"
sha256 = "ade2f01f3cf0308e563a4d3a04baa7ccfb48daf46fbe378291a235741062fe59"


[[file]]
path = "tests/safebox/attestd/test_server_output.py"
kind = "FILE"
sha256 = "1544b34dbc6be1d8fab5331fa0eac703596ebd0b4e7b6f379e89ce28710b4b08"


[[file]]
path = "src/trader_safebox/attestd/live_watch.py"
kind = "FILE"
sha256 = "682a01a52aed9005ac63db23389d2835bc61d37c4dae0d205d142e6a950d6332"


[[file]]
path = "tests/safebox/attestd/test_live_watch.py"
kind = "FILE"
sha256 = "4ae3a4f8b5c62395e5a6ad166ab0c70cd7ee19eb9f0e2862cc60901218925475"


[[file]]
path = "src/trader_safebox/attestd/signin.py"
kind = "FILE"
sha256 = "5ff733f3c451fc1b1f8744fd654f114dca2200b3f78ff249c079ed2f3004388a"


[[file]]
path = "tests/safebox/attestd/test_signin.py"
kind = "FILE"
sha256 = "b97152af7c34e0fd8914db549bf42c0528de39141b80b33a47e7713d849157d2"


[[file]]
path = "tests/safebox/attestd/test_signin_protocol.py"
kind = "FILE"
sha256 = "d38d725b0380b7d9a6a50501c3ca47a88b82f23822d51436ee1de1ad5aa5d738"


[[file]]
path = "tests/safebox/attestd/test_signin_server.py"
kind = "FILE"
sha256 = "31109ad2a5d4e1ac0e2c111d04a739adbe310937695618bc3004a7b6d1337d7e"


[[file]]
path = "src/trader_safebox/attestd/export.py"
kind = "FILE"
sha256 = "7beb88f06558e3f12fd2b22be4152d071851462748b15d3a9df1580d9447f164"


[[file]]
path = "tests/safebox/attestd/test_export.py"
kind = "FILE"
sha256 = "9b019955d8592f5a054f99c94fdd66e3b62f25a66012ae6d33ccb96182afccc9"


[[file]]
path = "tests/safebox/attestd/test_nonattested_episode.py"
kind = "FILE"
sha256 = "718c08f9a366e079e83016bdb87a3f24e40ebde4703faf82558fdf905adf32fd"


[[file]]
path = "src/trader_safebox/attestd/execution.py"
kind = "FILE"
sha256 = "b48595501555483087a28c0e53f52217dab4cf899d3551478b69fcfbe2494520"


[[file]]
path = "src/trader_safebox/attestd/helper_client.py"
kind = "FILE"
sha256 = "8ff2b41baa61665cc66f040421539e9939a478042ab54310689965f3fce84828"


[[file]]
path = "tests/safebox/attestd/test_execution.py"
kind = "FILE"
sha256 = "e90f45a6fbd164b4d168cc80926d5626e4976e4c477a7222955072a03c0602c6"


[[file]]
path = "tests/safebox/attestd/test_helper_client.py"
kind = "FILE"
sha256 = "a7d0950ab3800e43b9316eeb42eef42511813ab0e04d107f5f69d41ea4548214"


[[file]]
path = "src/trader_safebox/attestd/runtime.py"
kind = "FILE"
sha256 = "f53e567ea1f4d51509f07996cc6dc3544f68d86a5dad641837d99a3c8a995929"


[[file]]
path = "src/trader_safebox/attestd/__main__.py"
kind = "FILE"
sha256 = "09d9c8364a405b2c91ae0f1a04cae9342043ddb5e3a5a6e3ed35ffc07da67e41"


[[file]]
path = "tests/safebox/attestd/test_runtime.py"
kind = "FILE"
sha256 = "fd8a00a45ed25e552c939da802829c535b87531d0012a9e4761e7e21a4c8f9d1"


[[file]]
path = "src/trader_safebox/attestd/sbox_client.py"
kind = "FILE"
sha256 = "1f93d043416add4de724273ee3cb7ac2479ba7044ecfdbd137d39e2c127e1f9c"


[[file]]
path = "src/trader_safebox/gate/attest.py"
kind = "FILE"
sha256 = "595954a6c91393c7af5f3b334edda9ddd4054639101c8d51bf602ced06c81024"


[[file]]
path = "tests/safebox/attestd/test_sbox_client.py"
kind = "FILE"
sha256 = "0294ad31567d72736ef78f158b12981a91faaec89dcb146b3b086df53c32ad94"


[[file]]
path = "tests/safebox/gate/test_attest.py"
kind = "FILE"
sha256 = "b0f310e14fe71250210cb4dad09e40c758531221ca7eec83f6047ffe136efc85"


[[file]]
path = "src/trader_safebox/attestd/transport_policy.py"
kind = "FILE"
sha256 = "6569689054621ee8e5e4731a2253fb6b287de89645b69295f2763c17338a8d15"


[[file]]
path = "tests/safebox/attestd/test_transport_policy.py"
kind = "FILE"
sha256 = "91c8a1cb3782dccfeabf4b0d71e1870cbd25f68bdc2dfc25b2e583d79090d293"


[[file]]
path = "src/trader_safebox/consent/charter.py"
kind = "FILE"
sha256 = "ecc1c3efe00d37fe38271294631ad3fc7b00bb583ea6a9aa88cebb3a96967bfe"


[[file]]
path = "tests/safebox/test_charter.py"
kind = "FILE"
sha256 = "4c4a74eb1f2f07034afa49eaa6fa648cc7b1a04eea9ca4581b7ba406052d90a0"


[[file]]
path = "src/trader_safebox/attestd/accounts.py"
kind = "FILE"
sha256 = "831a5b357ce2b4c0356384b5bfac6070fb8a6392a01f9ba5d5f07a8c128df13c"


[[file]]
path = "tests/safebox/attestd/test_accounts.py"
kind = "FILE"
sha256 = "d655b2dcb57f2ee8944a25448536b4af29b9663dbe6658467175ac3db1fb8d47"


[[file]]
path = "src/trader_safebox/attestd/identity.py"
kind = "FILE"
sha256 = "d95600106fd82011a0b4f2b0cc7d173c24c054699e54c773e3bd4365696b5d07"


[[file]]
path = "tests/safebox/attestd/test_production_inputs.py"
kind = "FILE"
sha256 = "5310a1f611a75e11dcf7d218110b8f5268cafb4f7b987511b3e3e96446c66b91"


[[file]]
path = "tests/safebox/attestd/test_helper_terminal_eof.py"
kind = "FILE"
sha256 = "67145a795e9a11b47d2a2237b6a37704a3c1a77b62cce004196f37e5afb35fc1"



[[file]]
path = "src/trader_safebox/attestd/status_execution.py"
kind = "FILE"
sha256 = "eae0b7de028107fc2dae50e2507f6f69b060d68eaf6505ecd2e0e8af4d629c42"

[[file]]
path = "src/trader_safebox/attestd/status_protocol.py"
kind = "FILE"
sha256 = "8d2b3ddab99ed2e4e49443db2b5c80b88d3a89781e30f3d5b0e4ada2dd7d3569"

[[file]]
path = "tests/safebox/attestd/test_account_status_operation.py"
kind = "FILE"
sha256 = "7f4976fdb3cad041b6e2ffc3b7c82e63e8bd3d281b7e6e83d8c2e65030013514"

[[file]]
path = "tests/safebox/attestd/test_account_status_protocol.py"
kind = "FILE"
sha256 = "00e33cd511477ddbe951bebaeea4edec906303525825c33f748b97e25c5a8da9"

[[lock]]
name = "cffi"
version = "2.1.1"
sha256 = ["b0431303acaea1089ad4b3e9ce4e6518193def1118d4073ca848635ee4ea2e96", "58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1"]


[[lock]]
name = "cryptography"
version = "50.0.2"
sha256 = ["9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079", "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04"]


[[lock]]
name = "pycparser"
version = "3.0"
sha256 = ["b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992"]


[[lock]]
name = "websockets"
version = "17.2"
sha256 = ["42cbca10f82a8b2fb1536e8a0830ca6ceeb6bb3d8d64b766e0795369135654a8", "c63ff5a21f26bd0e6a8464b53fadbe174825c8718ac14180df45665eaacdb6af"]

# P4 AMD8 / SI1 original pure guard dependency; real SI2 Kraken data (never stub).


[[file]]
path = "src/trader_safebox/attestd/status_core_custody.py"
kind = "FILE"
sha256 = "74f618910ce20b20261629d8fd9ebad2fae8883f88e0c6ffc03eb8401a56921e"


[[file]]
path = "src/trader_safebox/attestd/status_core_rpc.py"
kind = "FILE"
sha256 = "353f908a68a73d5f67f30cfa7a9570167bbfceb6e72a74a12708eca1046777f3"


[[file]]
path = "src/trader_safebox/attestd/status_current_release.py"
kind = "FILE"
sha256 = "f6518cdb3dc6428444da27a924f6cbdf3becad4f03113d196721498a281a3f72"


[[file]]
path = "src/trader_safebox/attestd/status_current_wire.py"
kind = "FILE"
sha256 = "c7f5b61dffef6858ce7cd096cd257375d566d2e4c2db7f4ee80c10c8847036ef"


[[file]]
path = "src/trader_safebox/attestd/status_identity_match.py"
kind = "FILE"
sha256 = "e772285ad228f47e2c3bc4e4985bc6cfa2a691a5acda713ed2fab5cfe0523fa3"


[[file]]
path = "src/trader_safebox/attestd/status_identity_rpc.py"
kind = "FILE"
sha256 = "ec01eaa9a792faeed3f696db40842c2bee6223fea107d15566b5d04ae92c4bc1"


[[file]]
path = "tests/safebox/attestd/test_status_core_custody.py"
kind = "FILE"
sha256 = "e570ae14c370d070b1ddb167711139286f2559030a2a86139ea87c2ea64f918f"


[[file]]
path = "tests/safebox/attestd/test_status_core_rpc.py"
kind = "FILE"
sha256 = "5ba1dd063eab92cdae204bba17f623af47143ef97c0870727bfbac1f54d2d99a"


[[file]]
path = "tests/safebox/attestd/test_status_current_release.py"
kind = "FILE"
sha256 = "03bb50ba2810a7eee32373fc9157ea2e3758acb84e460bc1aa445dfca85e28e2"


[[file]]
path = "tests/safebox/attestd/test_status_current_wire.py"
kind = "FILE"
sha256 = "7ff77ff88e26919be6dda3658728e83b0a76ff2b48c6df63e1e8dc01572f3ee2"


[[file]]
path = "tests/safebox/attestd/test_status_identity_match.py"
kind = "FILE"
sha256 = "28c5ce21ebbee47483bf38918ddfda48e5c4fa1046b654e92da3f4569855ffd6"


[[file]]
path = "tests/safebox/attestd/test_status_identity_rpc.py"
kind = "FILE"
sha256 = "efe73837562179aaaeb1a75f75c472395e7f65a83235e77a9ede1a1d0623d087"


[[file]]
path = "tests/safebox/attestd/test_status_runtime.py"
kind = "FILE"
sha256 = "02e5d5a346c6560b6844b3b7758876501c29d04d652b0f0d6922942f05c4f5ae"


[[file]]
path = "tests/safebox/attestd/test_status_slot_ownership.py"
kind = "FILE"
sha256 = "f856930eca9f0f6263889630a6b36ed07e491ce2366348853c5bcfe261209f8d"


[[file]]
path = "tests/safebox/attestd/test_backend_profile_held.py"
kind = "FILE"
sha256 = "f3224c7030951dd20fcaf26900337f7caf321ab594b5c56334b6a9b545d1becf"


[[file]]
path = "tests/safebox/attestd/test_cancel_send_completion.py"
kind = "FILE"
sha256 = "d89e7c42eba9e817d20ab46e656f81f9d3915755a55194beefd2a17519916b0e"


[[file]]
path = "src/trader_safebox/attestd/account_core_rpc.py"
kind = "FILE"
sha256 = "c3a0385bc9389ddc52906ba18b3a2166ff42fd57586982d2e0cc22eecfe25e43"


[[file]]
path = "src/trader_safebox/attestd/account_execution.py"
kind = "FILE"
sha256 = "f313c995a3ffdcd49b5bfb6e37c5dfa0968c1837ecf1387a05c709963e3104cd"


[[file]]
path = "src/trader_safebox/attestd/account_protocol.py"
kind = "FILE"
sha256 = "16c62cf0c8d1bbdb26c5f6015f99264dd1c0588254bcb1301095d9d17b09a4d6"


[[file]]
path = "tests/safebox/attestd/test_account_execution.py"
kind = "FILE"
sha256 = "42237ae24160d52bd1cabff0f40e4a5ee7315c56a8d11c0fbcab43ae18c9663a"


[[file]]
path = "tests/safebox/test_existing_state_startup.py"
kind = "FILE"
sha256 = "4ac4ae30dbde404680bc44a1b000383231ce56bf42a09fb816579a32b27e0f56"


[[file]]
path = "tests/safebox/test_unrestored_root_runtime.py"
kind = "FILE"
sha256 = "31ac0d536850eb6d03fd62a54c1e565d77c17a9eb51d78d31987451abd12f57c"


[[file]]
path = "src/trader_safebox/bootstrap.py"
kind = "FILE"
sha256 = "9549589248d96b2d56c5f8142b9c955774f321d2d2c91b3191762db9d405a7f9"


[[file]]
path = "src/trader_safebox/vault/import_legacy.py"
kind = "FILE"
sha256 = "8d89ab0da6b6d301e47f24d4e66e6469918977fad0a91f3f52a83665f8e202e3"


[[file]]
path = "tests/safebox/test_root_initialization_transport.py"
kind = "FILE"
sha256 = "53035c5b1a3615a1cd54996bbe76d40eb22e47d244b61763a683c496e9ed2a67"


[[file]]
path = "tests/safebox/vault/test_import_legacy.py"
kind = "FILE"
sha256 = "bb9fc0c573e52473535824a814474626438df3df455f337f42da879866bd9cf4"


[[file]]
path = "tests/safebox/gate/test_h1_replay_rate.py"
kind = "FILE"
sha256 = "f53ede8d63bce280cf87b1d83d5aa93cf225056978c08761aee1c6aaef580894"


[[file]]
path = "tests/safebox/gate/test_h1_weight_read.py"
kind = "FILE"
sha256 = "5a2ba4001e100b4420f0ebf1e0395a45a3ffde667ff642c530e665c12878f3b9"


[[file]]
path = "src/trader_safebox/approve/web.py"
kind = "FILE"
sha256 = "fa628060034e2e08fe218d7a11223680841cbc8f8ef431cfc15d59603ea41b57"


[[file]]
path = "src/trader_safebox/approve/pairing.py"
kind = "FILE"
sha256 = "c9ffccd1905ce9c6fa5f04699976d7deed4d8dc693a02e0f57ac0c33ae96fad4"


[[file]]
path = "src/trader_safebox/approve/views.py"
kind = "FILE"
sha256 = "d6edc810fd677756e2f653b599e85f71f285f4df81750bcd10e3b63451a98dae"


[[file]]
path = "src/trader_safebox/approve/static/index.html"
kind = "FILE"
sha256 = "bdb5383f0ea53b48af449d893f32e7fc1b248bfdda8c78d4975f67c2a97a4124"


[[file]]
path = "src/trader_safebox/approve/static/pair.html"
kind = "FILE"
sha256 = "e9334c7faff461f2d0fc6d9d8bb72d7f3f1c6b431da955958266974288c6c4ed"


[[file]]
path = "src/trader_safebox/approve/static/app.css"
kind = "FILE"
sha256 = "016ce590ef1734430387f3ad4281aa849f3710f47c06f66d7c3827f251c464cc"


[[file]]
path = "src/trader_safebox/approve/static/app.js"
kind = "FILE"
sha256 = "d163c4883828bd4b500bf799a005f8eae5f1ad79b8f4f2324345e4308ae4e0b4"


[[file]]
path = "src/trader_safebox/approve/static/__init__.py"
kind = "FILE"
sha256 = "0305bf8d6901a73eed825a0994e8e265f261501807e43c710f3ac5a4c592a287"


[[file]]
path = "tests/safebox/approve/__init__.py"
kind = "FILE"
sha256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


[[file]]
path = "tests/safebox/approve/support.py"
kind = "FILE"
sha256 = "2c93b8188ff617dc84aaa3952be8e4bca5c8d8fd8e5c46ecf365b81c7fd2c28d"


[[file]]
path = "tests/safebox/approve/test_pairing.py"
kind = "FILE"
sha256 = "bfd336a600d216254119f72f86c9710404905d6bf5685dbde608c835f9daf961"


[[file]]
path = "tests/safebox/approve/test_page.py"
kind = "FILE"
sha256 = "cf15a1741cbdaaa97207d99528c0337e9ec8824077e75d3fe2eab12bd1208015"


[[file]]
path = "tests/safebox/approve/test_mutations.py"
kind = "FILE"
sha256 = "b22585de06d90a0fa1c71decabd8c2e1edbfc34f71418c2c9d68199ca5e0baf0"


[[file]]
path = "tests/safebox/approve/test_load.py"
kind = "FILE"
sha256 = "238f02240244d9b7bc8a4f2e1f4a59858e36adbcfb7fd1a6a32f29cd69ae0d19"


[[file]]
path = "tests/safebox/approve/test_static.py"
kind = "FILE"
sha256 = "0532490053ee9d08e4d35dc00f94f3437456255a389497ffbcd2445d9e2d8dec"


[[file]]
path = "tests/safebox/attestd/test_current_account_status_protocol.py"
kind = "FILE"
sha256 = "1d29c5823ce759c78d2bdc795e79c6a2d2af085ed2ea1f34894db517e58345aa"


[[file]]
path = "tests/safebox/attestd/test_current_status_context.py"
kind = "FILE"
sha256 = "6947d351b9a7318030f79e698be6f42b5b483778097fc4630293b879a8013399"


[[file]]
path = "tests/safebox/attestd/test_current_status_native_execution.py"
kind = "FILE"
sha256 = "9fc36b7b588f9d7065096773d36a95943e8749b057dc3b9ab46db354c4c82fb0"
