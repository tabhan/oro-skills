# Core logic + configuration (data) driven design

## When

Any design or plan that turns a client requirement into behaviour: a new mode, environment, website, organization,
market, domain layout, provider or per-client variant. Check it in the plan and again in review.

## Decision

Build one small generic core; let configuration and data choose its behaviour. A requirement becomes a value (env /
`.env-app` parameter, system config setting at the right scope, feature toggle, data row), not a code path.

Smells that a requirement was translated literally into code:

- a branch on a mode, environment, client, website or organization name (`if ($env === 'test')`,
  `kernel.environment` deciding business behaviour, `if ($website->getName() === 'X')`);
- a per-variant copy of a bundle, service, layout, compose file, nginx config or fixture that differs only in values;
- a special case for one record or one client inside generic logic;
- a second code path for something that differs only in a number, a URL, a name or a list.

Checklist (plan and review):

1. Is a client requirement translated into a code branch where a config value or a data row would do?
2. Do the variants run the same code, service definitions and URL/port scheme, differing only in values?
   (Twelve-Factor: dev/prod parity, config in the environment.)
3. Where does each value live (env parameter, system config with which scope, entity data), who owns it, and does a
   missing or bad value fail early?
4. Is the decision made in one place (a feature voter, a config read in one service) and passed in, not re-derived at
   each use?
5. Limits (below): is this configurability needed now?

## Recipe (Oro)

- Deploy-varying values (URLs, credentials, hosts, which stack runs): environment parameters / `.env-app*`, never a
  check on the environment name in code.
- Admin-changeable behaviour: a system configuration setting (`Configuration` class with `SettingsBuilder::append()`,
  form tree in `Resources/config/oro/system_configuration.yml`), read through `oro_config.manager`
  (`ConfigManager::get()`); pick the scope (global, organization, website, user) that matches who varies. Docs: System
  Configuration.
- On/off of a capability (routes, workflows, datagrids, operations together): a feature in
  `Resources/config/oro/features.yml` whose `toggle` names a system config key; services implement
  `FeatureToggleableInterface` (`FeatureCheckerHolderTrait`); non-config conditions go in a voter tagged
  `oro_featuretogle.voter`, so the decision lives in one place. Docs: Feature Toggle.
- Swappable implementations (providers): interface + DI-tag registry resolved by a configured key
  (`design-rules.md`), not an `if` on the vendor.
- Business variants merchants change: entity data (price lists, websites, localizations, content), not constants.
- Infrastructure variants (compose, nginx, CI): one template rendered from values; the stack/compose project is a value.

## Worked example (e2e environment)

Before: the e2e environment had its own compose file, its own port plan, its own nginx container, its own env assembly,
and mode checks in code. After: e2e is an ordinary mode. dev, prod and e2e run the same source, URLs, ports scheme and
service definitions. Which container set (compose project) and which app set run is a value in the env files; dev and
prod point at the same set by configuration, e2e at another. Code never branches on the mode. Likewise "two domains vs
one domain" became one nginx render driven by two configured URLs (equal or different), not two code paths.

## Limits (when NOT to make it configurable)

- One known variant and no second in sight: hard-code it (YAGNI). Extract the value when the second variant arrives.
- No owner: a system config field nobody sets or documents is dead weight; every setting needs an owner and a default.
- Config that encodes logic (conditions, expressions, rule lists in YAML or a config field) is code without types, tests
  or review; past that point write code (the "configuration complexity clock"). Oro's own expression-based tools
  (workflows, operations) are the exception where the platform provides that language.
- Untested combinations: each toggle doubles the states. Test the configurations you ship, not the product; keep
  toggles few and remove temporary ones (Fowler).
- Configuration is for what varies between deploys, scopes or tenants. Internal wiring (DI, routing) is code.

## Gotchas

- Moving a mode check into a setting named after the mode (`is_e2e`) changes nothing; the value must describe what
  differs (a URL, a stack name, a provider key).
- Follow Oro precedent: if Oro already has a setting or feature for it, use it (`aaxis-oro atlas search <keyword>`).

## Official pointers

- Oro System Configuration: https://doc.oroinc.com/backend/system-configuration/ (documentation)
- Oro Feature Toggle: https://doc.oroinc.com/backend/feature-toggle/ (documentation)
- Oro Configuration Reference: https://doc.oroinc.com/backend/configuration/ (documentation)
- Twelve-Factor III Config: https://12factor.net/config and X Dev/prod parity: https://12factor.net/dev-prod-parity
  (methodology)
- E. S. Raymond, The Art of Unix Programming, Rules of Representation and Separation:
  http://www.catb.org/esr/writings/taoup/html/ch01s06.html (opinion)
- M. Fowler / P. Hodgson, Feature Toggles: https://martinfowler.com/articles/feature-toggles.html (opinion)
- M. Hadlow, The Configuration Complexity Clock:
  https://mikehadlow.blogspot.com/2012/05/configuration-complexity-clock.html (opinion; the limit)
