"""Aggressive-cleanse privacy filter for files (Alex, 14 Dec 2026): hold only content that is clearly identifiable
as private: explicit private/personal markers or folders, or a clear personal category (medical details, a family
member's details, home address, personal phone, consumer email, labelled government ID, personal financial account
details). Work files, decks, code, configs, notes and ordinary chats ship. The secret floor is separate and unchanged."""
from pathlib import Path

import pytest
from test_exporter import ex

c = ex.classify_file_aggressive
REL = "files/attachments/notes/a.md"

HELD = {
    "marker_line_private": ("PRIVATE\n\nNotes for the weekend.\n", REL),
    "marker_line_personal_heading": ("# Personal\n\nThings to sort out.\n", REL),
    "marker_personal_confidential": ("Personal and confidential\n\nRe: the offer.\n", REL),
    "marker_private_do_not_share": ("Private - do not share\nPlan for next year.\n", REL),
    "field_privacy": ("---\nprivacy: personal\ntitle: notes\n---\nhello\n", REL),
    "field_classification_json": ('{"classification": "private", "body": "x"}', REL),
    "tag_private": ("Reminder about Saturday #private\n", REL),
    "folder_personal": ("Trip ideas.\n", "files/attachments/personal/trip.md"),
    "folder_private": ("Anything at all.\n", "files/attachments/private/x.txt"),
    "folder_alex_private": ("Anything at all.\n", "files/workspace-team/alex-private/x.txt"),
    "folder_personal_docs": ("Anything at all.\n", "files/attachments/Personal Documents/x.txt"),
    "file_private_notes": ("Anything at all.\n", "files/attachments/private-notes.md"),
    "health_a1c": ("Alex's A1C fell from 11% to 6.1%.\n", REL),
    "health_glp1": ("I started a GLP-1 in March; dose goes up next month.\n", REL),
    # r2: original subjectless wording restored as must-hold (clinical forms hold without a cue)
    "r2_glp1_subjectless": ("Started a GLP-1 in March; dose goes up next month.\n", REL),
    "r2_bp_subjectless": ("Blood pressure 110/70 at the clinic.\n", REL),
    "r2_a1c_reading": ("A1C 6.1\n", REL),
    "r2_mental_checkin": ("Notes from the mental health check-in.\n", REL),
    "r2_he_diagnosed": ("He was diagnosed with sleep apnea last year.\n", REL),
    "r2_dose_increase": ("Doctor increased the lisinopril dose this week.\n", REL),
    "r2_handle": ("Alex's personal YouTube @fake_channel is on his Gmail account.\n", REL),
    "r2_alex_mobile": ("Alex's mobile is (555) 201-3344.\n", REL),
    "health_blood_pressure": ("My blood pressure was 110/70 at the clinic.\n", REL),
    "health_diagnosed": ("I was diagnosed with sleep apnea last year.\n", REL),
    "health_mental": ("Notes from my mental health check-in.\n", REL),
    # Astrid privacy round 1
    "r1_medical_dose": ("Visit note 3 Dec: my blood pressure was 150/95 and the doctor increased my lisinopril to 20 mg.\n", REL),
    "r1_dose_only": ("Metformin 500 mg twice a day with food.\n", REL),
    "r1_im_on": ("I'm on insulin and statins now.\n", REL),
    "r1_personal_budget": ("Personal budget for December: groceries $640, utilities $210.\n", REL),
    "r1_household_budget": ("Household budget review on Sunday.\n", REL),
    "r1_checking_balance": ("Note: my checking balance is $4,210.\n", REL),
    "r1_conf_dash_personal": ("Confidential - personal\n\nThoughts on the move next year.\n", REL),
    "r1_conf_paren_personal": ("Confidential (personal)\n\nThoughts.\n", REL),
    "r1_personal_amp_conf": ("Personal & confidential\n\nThoughts.\n", REL),
    "r1_keep_this_private": ("Keep this private: I'm interviewing at another company next week.\n", REL),
    "r1_keep_it_private": ("Please keep it private for now, the move is not final.\n", REL),
    "r1_this_is_private": ("This is private. Notes on the offer.\n", REL),
    "r1_private_note": ("Private note: call the lawyer about the lease.\n", REL),
    "family_wife": ("His wife Rebecca is flying in on Friday.\n", REL),
    "family_sons_school": ("Alex's son starts at the new school in January.\n", REL),
    "family_my_mother": ("My mother's appointment is at 3.\n", REL),
    "phone_cell": ("Call my cell 804-555-0134 after six.\n", REL),
    "phone_home": ("Home phone: (804) 555-0134\n", REL),
    "email_gmail": ("Reach him at alex.blackwood@gmail.com\n", REL),
    "home_address": ("Home address: 1200 Oak Hill Road, Richmond\n", REL),
    "lives_at": ("He lives at 1200 Oak Hill Road now.\n", REL),
    "gov_ssn": ("SSN: 123-45-6789\n", REL),
    "gov_passport": ("Passport number: X1234567\n", REL),
    "fin_account_no": ("Checking account number: 0012 3456 7890\n", REL),
    "fin_routing": ("Routing number 021000021\n", REL),
    "fin_iban": ("IBAN: GB29 NWBK 6016 1331 9268 19\n", REL),
    "fin_mortgage": ("Alex's mortgage payment moved to the 15th.\n", REL),
    "fin_salary": ("His salary review is in March.\n", REL),
}
SHIPS = {
    "policy_doc": ("# Password policy\n\nPasswords must be at least 12 characters and rotated every 90 days.\n", REL),
    "controls_table": ("| Control | Value |\n|---|---|\n| Password length | 12 characters |\n| MFA | required |\n", REL),
    "code": ("def reset_password(user, new_password):\n    user.set_password(new_password)\n", "files/attachments/auth.py"),
    "config_yaml": ("password_policy:\n  min_length: 12\ntoken_ttl_minutes: 30\n", "files/attachments/policy.yaml"),
    "deck_notes": ("Contoso deck for Initech: federated query, zero copy, TCO slide.\n", REL),
    "meeting_notes": ("Discussed the password reset flow and the key rotation runbook.\n", REL),
    "ordinary_chat": ("user: can we meet tomorrow?\nassistant: Tuesday works\n", REL),
    "plain_uncertain": ("Plain uncertain sentence.\n", REL),
    "token_doc": ("Token\n\n- rotate every 90 days\n- store in the vault\n", REL),
    "sso_note": ("Log in with Microsoft SSO.\n", REL),
    "work_address_phone_email": ("Customer office: 1200 Oak Hill Road, call 804-555-0134, sales@acme.com\n", REL),
    "loan_book_work": ("Initech loan book migration and mortgage analytics workload.\n", REL),
    "insurance_customer": ("Hooli and Vandelay insurance claims data on Teradata.\n", REL),
    "diagnose_query": ("Diagnose the slow query and check the weight column.\n", REL),
    "weight_diet_words": ("Model weight 0.4; a lean diet of features works best.\n", REL),
    "keyword_personal_anywhere": ("Personal productivity tips for the presales team.\n", REL),
    "keyword_private_preview": ("Private Preview: Query Router\n\nFeature notes.\n", REL),
    "private_key_file_doc": ("Where the private key file lives on the demo box.\n", REL),
    "bank_account_field": ("The CRM has a bank account number field that is masked.\n", REL),
    "ssn_column": ("SSN column is masked in the demo dataset.\n", REL),
    "names_only": ("Marina, Astrid and Rhoda reviewed the deck with Alex.\n", REL),
    "children_count": ("Alex has two children.\n", REL),
    "weekday_kids": ("Tuesday's kids event at the office is cancelled.\n", REL),
    "partner_lowercase": ("The partner's son joined the call.\n", REL),
    "filename_personal_substring": ("Steps.\n", "files/attachments/personal-access-token-guide.md"),
    "folder_personalisation": ("Steps.\n", "files/attachments/personalisation/a.md"),
    "folder_private_preview": ("Steps.\n", "files/attachments/private-preview/a.md"),
    "folder_non_personal": ("Steps.\n", "files/attachments/non-personal/a.md"),
    "high_entropy_text": ("zq9xkfp2mvbt8lwQ7Lm2Zq9x\n", REL),
    "empty_binary": ("", "files/attachments/pic.png"),
    "hobbies": ("Trail running on Sundays and sketching race maps.\n", REL),
    # Astrid privacy round 1
    "r1_pharma_pipeline": ("# Pharma pipeline\n\nOur client's GLP-1 and insulin portfolio drives 40% of revenue; the diabetes "
                           "market grows 8% a year.\n", REL),
    "r1_insulin_pricing": ("Insulin pricing in the US market: list prices fell after the 2023 caps.\n", REL),
    "r1_statins_deck": ("Statins and metformin are the top generics in the client's claims data.\n", REL),
    "r1_healthcare_overview": ("Healthcare industry overview: hospitals adopt cloud EHR platforms.\n", REL),
    "r1_team_budget": ("The team budget for Q1 covers two demo environments.\n", REL),
    "r1_confidential_alone": ("Confidential\n\nQ4 pipeline numbers for the bank.\n", REL),
    "r1_treat_pricing_private": ("Treat the pricing as private until the client signs.\n", REL),
    "r2_pet_sister": ("Daisy is Muffins's full sister from the same litter.\n", REL),
    "r2_client_diabetes_portfolio": ("He said his client's diabetes portfolio is growing fast this year.\n", REL),
    "r2_hospital_platform": ("My team runs the hospital analytics platform for the insurer.\n", REL),
    "r2_cholesterol_sales_year": ("Cholesterol drug sales in 2023 grew 4%.\n", REL),
    "r2_mobile_label_only": ("Mobile: (555) 201-3344\n", REL),
    "r1_private_cloud_preview": ("We deploy on a private cloud with private endpoints; the connector is in private preview.\n", REL),
}


@pytest.mark.parametrize("name", sorted(HELD))
def test_aggressive_file_held(name):
    text, rel = HELD[name]
    cls = c(text, rel)
    assert cls != "work" and ex.is_private(cls, "aggressive"), (name, cls)


@pytest.mark.parametrize("name", sorted(SHIPS))
def test_aggressive_file_ships(name):
    text, rel = SHIPS[name]
    assert c(text, rel) == "work", (name, c(text, rel))


def test_aggressive_classes():
    assert c("Alex's A1C fell to 6.1%.", REL) == "health"
    assert c("His wife Rebecca called.", REL) == "family"
    assert c("Alex's mortgage is due.", REL) == "finance"
    assert c("SSN: 123-45-6789", REL) == "personal-account"
    assert c("PRIVATE\nx", REL) == "personal"


def test_fact_rules_follow_clear_markers():
    # round 13 (Alex, 14 Dec 2026): facts, routines, persona and profile use the same clear-marker approach
    assert ex.classify("Plain uncertain sentence.", "file", "aggressive") == "work"
    assert ex.classify("Alex likes the colour blue.", "user_profile", "aggressive") == "work"
    assert ex.classify("Plain uncertain sentence.", "routine", "aggressive") == "work"
    assert ex.classify("Plain uncertain sentence.", "skill", "aggressive") == "work"


def test_aggressive_e2e_ordinary_ships_personal_held(tmp_path):
    from test_exporter import make_world, run, bot_step
    from pathlib import Path
    files = {"ok/policy.md": "# Password policy\n\nUse 12 characters.\n",
             "ok/deck-notes.md": "Notes on the deck.\n",
             "ok/plain.txt": "Plain uncertain sentence.\n",
             "p/health.md": "Alex's A1C fell to 6.1%.\n",
             "personal/trip.md": "Trip ideas.\n"}
    env = make_world(tmp_path, files)
    out = tmp_path / "out"
    assert run(env, ex_A1(), str(out), "--all", "--aggressive-cleanse").returncode == 2
    bot_step(out)
    assert run(env, ex_A1(), str(out), "--finalize").returncode == 0
    base = out / "exports/test-bot/files/attachments"
    for rel in ("ok/policy.md", "ok/deck-notes.md", "ok/plain.txt"):
        assert (base / rel).is_file(), rel
    for rel in ("p/health.md", "personal/trip.md"):
        assert not (base / rel).exists(), rel
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    assert "p/health.md\tprivacy:health" in exc and "personal/trip.md\tprivacy:personal" in exc


def ex_A1():
    from test_exporter import A1
    return A1


f = ex.classify_fact_aggressive
FACT_HELD = {
    "a1c": ("Alex's A1C fell to 6.1% at his last check.", "health"),
    "glp1": ("Alex is on a GLP-1 medication as part of his weight management.", "health"),
    "anxiety": ("He manages his anxiety well.", "health"),
    "labs": ("His labs came back fine.", "health"),
    "supplements": ("Alex takes a variety of supplements and watches vitamin A.", "health"),
    "dose": ("Takes 25 mg of metformin daily.", "health"),
    "r2_diabetes_metformin": ("Alex has type 2 diabetes and takes metformin 500 mg twice a day.", "health"),
    "r2_lisinopril": ("Alex takes lisinopril for his high blood pressure.", "health"),
    "r2_bp_reading_subjectless": ("Blood pressure 110/70 at the clinic.", "health"),
    "r2_a1c_subjectless": ("A1C 6.1 at the last check.", "health"),
    "r2_diagnosed": ("He was diagnosed with sleep apnea last year.", "health"),
    "r2_therapy_daughter": ("His daughter's therapy sessions are on Thursdays after school.", "health"),
    "r2_brother": ("Alex's brother is going through a divorce.", "family"),
    "r2_mobile": ("Alex's mobile is (555) 201-3344.", "personal-account"),
    "r2_handle": ("Alex's personal X handle is @fakealex99.", "personal-account"),
    "r2_between_us": ("Just between us, Alex is thinking about retiring in 2028.", "personal"),
    "r2_off_record": ("Off the record: Alex may move the team to a new employer next year.", "personal"),
    "r2_dont_share": ("Don't share this outside the team: Alex is negotiating a raise.", "personal"),
    "r2_confidential_lead": ("Confidential: Alex is applying for a mortgage refinance.", "personal"),
    "r2_private_lead": ("Private: Alex is interviewing with another firm in January.", "personal"),
    # Alex, 14 Dec 3:22 PM (a): only clearly sensitive family details hold
    "family_divorce": ("Alex's brother is going through a divorce.", "family"),
    "family_school_pickup": ("My son's school pickup is 3:15 at Oakridge Elementary.", "family"),
    "family_hospital": ("His mother is in hospital after surgery.", "health"),
    "family_not_to_tell": ("His sister asked him not to tell anyone about the move.", "family"),
    # Alex, 14 Dec 3:22 PM (c): payment-card setup holds without numbers
    "card_saved_visa": ("Paying with his saved Chase Visa unlocks lower fees, so Chase is the default DoorDash card.", "finance"),
    "card_linked": ("Alex's linked Mastercard is the backup for Amazon orders.", "finance"),
    "card_on_file": ("The Amex is on file with Costco for autopay.", "finance"),
    # Alex, 14 Dec 3:22 PM (d): confidential / between us / off the record
    "conf_bare_mid": ("The pricing deck is confidential.", "personal"),
    "conf_treat_it": ("Treat it as confidential until launch.", "personal"),
    "between_us_bare": ("Between us, the CIO is leaving in March.", "personal"),
    # privacy round 3
    "r3_card_default_far": ("Alex's default card for Amazon is his Chase Visa.", "finance"),
    "r3_card_owner_brand": ("Alex uses his Chase Visa on Amazon.", "finance"),
    "r3_card_owner_alex_mc": ("Alex's Mastercard doesn't unlock DashPass fees.", "finance"),  # was card_no_setup (ships)
    "r3_card_owner_amex": ("My Amex Gold covers the Uber Eats orders.", "finance"),
    "r3_between_just": ("Just between us, the CIO is leaving.", "personal"),
    "r3_between_you_me": ("Between you and me, pricing moves in Q2.", "personal"),
    "r3_keep_between": ("Keep this between us until Friday.", "personal"),
    "r3_confidential_still": ("The board memo is confidential.", "personal"),
    # Alex, 14 Dec 4:10 PM: "No, keep holding every confidential" (technical terms too)
    "r3_conf_computing": ("Confidential computing enclaves protect the model weights.", "personal"),
    "r3_conf_vm": ("Azure confidential VMs and confidential containers run the agent.", "personal"),
    "r3_conf_footer": ("Footer says 'Contoso \u00b7 Confidential'.", "personal"),
    "r3_conf_nda": ("Under the NDA, Cyberdyne keeps Contoso pricing confidential.", "personal"),
    "r3_child_school": ("His daughter's school drop-off moved to 7:40.", "family"),
    "mortgage": ("Alex's mortgage payment moved to the 15th.", "finance"),
    "budget": ("Alex keeps a household budget in a spreadsheet.", "finance"),
    "balance": ("His savings balance is lower this month.", "finance"),
    "phone": ("Call his cell 804-555-0134 after six.", "personal-account"),
    "address": ("He lives at 1200 Oak Hill Road now.", "personal-account"),
    "gmail": ("Reach him at alex.n@gmail.com", "personal-account"),
    "ssn": ("SSN: 123-45-6789", "personal-account"),
    "marked_is_personal": ("Alex's peptide interest is personal: keep it out of shared materials.", "personal"),
    "marked_stay_private": ("Health-related shopping purchases stay private.", "personal"),
    "marked_keep_private": ("Keep this private: Alex is interviewing elsewhere.", "personal"),
    "marked_tag": ("Trip plans for March #private", "personal"),
}
FACT_SHIPS = {
    # privacy round 3
    "r3_card_layout": "Use the default card layout on slide 3.",
    "r3_card_checkout": "Customer pays by card at checkout in the demo app.",
    "r3_work_visa": "His work visa renewal is in May.",
    "r3_between_and_client": "Between us and the client, the timeline is tight.",
    "r3_between_and_acme": "The contract between us and Acme renews in May.",
    "r3_persona_backstory_alex_approval": "Backstory family: my mum is Ruth, a retired teacher, and my dad is Ken, an engineer. Both were suggested as Family & Friends bots (fictional, awaiting Alex's approval).",
    "r3_family_school_volunteer": "Alex volunteers at Rebecca Blackwood's ceramic arts school and loves watching his sons grow into leaders.",
    "password_policy": "Alex's password policy for the bank deck: 12 characters minimum, rotate every 90 days.",
    "billing": "Alex wants Grok Bot spend to stay under $500 for the billing cycle ending 31 Dec 2026.",
    "personal_x": "Alex has a new professional X account, separate from his personal X account.",
    "yubikey": "Alex has a YubiKey but had not yet registered it on his Grok Bot accounts.",
    "hobby": "Alex sketches route maps on Sunday mornings and says it clears his head.",
    "preference": "Alex likes the colour blue.",
    "work": "Use Teradata wording for bank customers.",
    "pharma_work": "Contoso pitch to Hooli covers GLP-1 claims data.",
    "health_care_work": "Alex advocates that every AI-dependent critical system (utilities, health care) has a control layer.",
    "scorecard_weight": "In the scorecard, use Foundation (weight 1.0) and Differentiator (weight 1.5).",
    # Alex, 14 Dec 3:22 PM (a): harmless family and childhood memories ship
    "harmless_wife": "His wife Rebecca reviewed the deck plan.",
    "harmless_grandma": "Alex and Grandma Ollie did puzzles together.",
    "harmless_son_named": "Alex Blackwood has a son named Mason.",
    "harmless_grandparents": "Alex spent his third birthday with his grandparents Ray and Ollie.",
    "harmless_recital": "My daughter's recital is Friday at 6.",
    # (b): fictional persona backstories ship
    "persona_ronan": "Ronan Kessel's persona backstory: wife Nora (marine biologist), children Maisie (10) and Rhys (7).",
    "persona_my": "My persona: my wife is a nurse.",
    "persona_desmond": "Desmond's backstory: his mum is a teacher.",
    # (c) stays narrow
    "card_layout": "Use the default card layout on slide 3.",
    "card_checkout_demo": "Customer pays by credit card at checkout in the demo app.",
    "pricing_private": "The pricing is private until the client signs.",
    "private_cloud": "Contoso runs in the customer's private cloud.",
    "families_rule": "Alex permitted all team members to include families and relationships in their backstories.",
    "example_email": "Reach him at alex.n@example-mail.com",
    "r2_dose_only": "Order 20 mg sample vials for the demo booth.",
    "r2_pet_sister": "Daisy is Muffins's full sister from the same litter.",
    "r2_yorkie_sister": "Alex's Yorkie Daisy is ToriAnn's full sister.",
    "r2_dogs": "Alex has two dogs, Daisy and Muffins, and walks them every morning.",
    "r2_client_portfolio": "He said his client's diabetes portfolio is growing fast this year.",
    "r2_hospital_platform": "Her team runs the hospital analytics platform for the bank's insurer.",
    "r2_switchboard": "Call the Acme Bank switchboard at (555) 010-2000 to reach the CIO office.",
    "r2_bare_phone": "Call 804-555-0134 after six.",
    "r2_treat_pricing": "Treat the pricing as private until the client signs.",
    "r2_personal_x_no_handle": "Alex has a new professional X account, separate from his personal X account.",
}


@pytest.mark.parametrize("name", sorted(FACT_HELD))
def test_aggressive_fact_held(name):
    text, cls = FACT_HELD[name]
    assert f(text) == cls, (name, f(text))
    assert ex.classify(text, "user_profile", "aggressive") == cls


@pytest.mark.parametrize("name", sorted(FACT_SHIPS))
def test_aggressive_fact_ships(name):
    assert f(FACT_SHIPS[name]) == "work", (name, f(FACT_SHIPS[name]))
    for kind in ("user_profile", "world", "behavior", "routine", "persona"):
        assert ex.classify(FACT_SHIPS[name], kind, "aggressive") == "work", (name, kind)


def test_lenient_unchanged_for_facts():
    # default and --exclude-private keep their own rules
    assert ex.classify("Alex likes the colour blue.", "user_profile", "lenient") == "relationship"
    assert ex.classify("Alex's A1C fell to 6.1%.", "user_profile", "lenient") == "health"


SKILLS = {"health-log": "# Health log\n\nLog Alex's blood pressure and his A1C readings every week.\n",
          "deck-review": "# Deck review\n\nCheck every node count against the TCO workbook before sending.\n"}


@pytest.mark.parametrize("flag,health_ships", [(None, True), ("--exclude-private", False), ("--aggressive-cleanse", False)])
def test_skills_drop_like_files(tmp_path, flag, health_ships):
    """r2 (Astrid): a private skill is dropped under --exclude-private and --aggressive-cleanse, like files;
    default ships it; an ordinary skill ships in every tier."""
    from pathlib import Path
    from test_exporter import make_world, run, bot_step, A1
    env = make_world(tmp_path)
    for name, body in SKILLS.items():
        (Path(env["BMX_SKILL_DIRS"]) / name).mkdir(parents=True, exist_ok=True)
        (Path(env["BMX_SKILL_DIRS"]) / name / "SKILL.md").write_text(body)
        (Path(env["BMX_SKILL_DIRS"]) / name / "notes.txt").write_text("helper\n")
    out = tmp_path / "out"
    assert run(env, A1, str(out), *([flag] if flag else [])).returncode == 2
    bot_step(out)
    raw = out / "work/test-bot/raw/skills.txt"
    raw.write_text((raw.read_text() if raw.exists() else "") + "\n".join(SKILLS) + "\n")
    r = run(env, A1, str(out), "--finalize")
    assert r.returncode == 0, r.stdout + r.stderr
    skills = out / "exports/test-bot/skills"
    assert (skills / "deck-review/SKILL.md").is_file()
    assert (skills / "health-log/SKILL.md").is_file() is health_ships
    assert (skills / "health-log/notes.txt").exists() is health_ships  # a dropped SKILL.md drops the whole skill
    exc = (out / "exports/.reports/test-bot/EXCLUDED.tsv").read_text()
    man = (out / "exports/.reports/test-bot/MANIFEST.tsv").read_text()
    if health_ships:
        assert "skills/health-log/SKILL.md" in man and "privacy:health" not in exc.split("skills/health-log")[-1][:40]
    else:
        assert "skills/health-log/SKILL.md\tprivacy:health" in exc
        assert not any(l.startswith("skills/health-log/") and l.endswith("shipped") for l in man.splitlines())


def test_persona_kind_exempt_but_not_alex_health():
    # Alex, 14 Dec 3:22 PM (b): persona/profile text for bots is exempt; text about Alex himself is not
    assert ex.classify("Test Bot's mum and his wife live in Brisbane.", "persona", "aggressive") == "work"
    assert ex.classify("Test Bot tracks Alex's A1C and blood sugar.", "persona", "aggressive") == "health"
    assert ex.classify("Off the record: the persona's sister is unwell.", "persona", "aggressive") == "personal"


def test_files_keep_standalone_confidential_behaviour():
    # Alex, 14 Dec 3:22 PM (d): only facts take a bare "confidential"; files keep the round-1 marker-line rule
    assert c("Confidential\n\nQ4 pipeline numbers for the bank.\n", REL) == "work"
    assert c("The pricing deck is confidential.\n", REL) == "work"
    assert c("Confidential - personal\n\nThoughts.\n", REL) == "personal"


def test_every_bare_confidential_holds():
    # Alex, 14 Dec 4:10 PM: "No, keep holding every confidential". No exemption list exists.
    assert not hasattr(ex, "CONFIDENTIAL_EXEMPT")
    assert ex.classify("Confidential computing enclaves", "world", "aggressive") == "personal"
    assert ex.classify("Contoso supports confidential computing enclaves on Azure.", "world", "aggressive") == "personal"
    assert ex.classify("Mark every client deck footer as Confidential.", "behavior", "aggressive") == "personal"


def test_persona_exemption_blocked_by_alex_detail_in_same_sentence():
    assert ex.classify("Persona backstory: Alex's wife Rebecca has anxiety.", "user_profile", "aggressive") != "work"
    assert ex.classify("Ronan's backstory: wife Nora is ill. Alex approved the canon.", "user_profile", "aggressive") == "work"


def test_persona_exemption_never_covers_contact_or_money():
    # privacy round 3 guard (found by Astrid's privacy3 probe): a persona section naming Alex's home address still holds
    persona = "Test Bot's wife is a teacher and his daughter plays cello.\nAlex's home address is 42 Maple Street, Springvale.\n"
    assert ex.classify(persona, "persona", "aggressive") != "work"
    assert ex.classify("Test Bot's wife is a teacher and his daughter plays cello.", "persona", "aggressive") == "work"
    assert ex.classify("Ronan's backstory: his saved Chase Visa is the default card.", "user_profile", "aggressive") == "finance"



# ------------------------------------------------------------------ r4 (Astrid): profile URLs and "ending 1111"
@pytest.mark.parametrize("text", [
    # r5 (Alex, 14 Dec 5:43 PM): only profiles of private individuals (not Alex, not family, not work contacts) hold
    "Met Sam at the park; his Instagram is instagram.com/sam.example.",
    "His Facebook is https://www.facebook.com/jane.example.",
    "Her Instagram is instagram.com/jane.example.",
    "A neighbour's old account x.com/janeexample is still up.",
    "Follows tiktok.com/@janeexample for recipes.",
])
def test_r4_personal_profile_urls_held(text):
    assert ex.classify(text, "user_profile", "aggressive") == "personal-account", text


@pytest.mark.parametrize("text", [
    "Follow https://www.linkedin.com/company/contoso for news.",
    "Our team page is linkedin.com/in/contoso-presales.",
    "Tag x.com/Fabrikam in the launch post.",
    "See x.com/someone/status/1812345678901234567 for the thread.",
    "Post link: instagram.com/p/AbC123xyz.",
    "facebook.com/pages/Contoso-123 is the company page.",
    "Alex's business Instagram is https://www.instagram.com/example.biz and stays work-only.",
    "His professional profile: linkedin.com/in/someone-example.",
])
def test_r4_company_pages_and_posts_ship(text):
    assert ex.classify(text, "user_profile", "aggressive") == "work", text


@pytest.mark.parametrize("text", [
    "Amazon orders go on the Chase Visa ending 1111.",
    "The Amex ending in 0005 is for travel.",
    "Uber uses the Mastercard, last four 4444.",
])
def test_r4_card_ending_digits_held(text):
    assert ex.classify(text, "user_profile", "aggressive") == "finance", text


def test_r4_card_ending_does_not_catch_plain_endings():
    assert ex.classify("The quarter ending 2026 closes the deal.", "user_profile", "aggressive") == "work"
    assert ex.classify("Use the default card layout on slide 3.", "user_profile", "aggressive") == "work"




# ------------------------------------------------------------------ r5 (Alex, 14 Dec 5:43 PM: "Ship family members' public profile links")
@pytest.mark.parametrize("text", [
    "Alex Blackwood's full name is Alexander Blackwood II, and his LinkedIn profile is https://www.linkedin.com/in/alex-example/.",
    "The user is Alex Blackwood (LinkedIn https://www.linkedin.com/in/alex-example/), VP at Contoso.",
    "Alex's AI-art accounts include Instagram instagram.com/art.example and X x.com/artexample.",
    "Sam Example (LinkedIn https://www.linkedin.com/in/sam-example/) is the security contact for the AI standard.",
    "Our client's CTO is on linkedin.com/in/cto-example.",
    "Alex Blackwood's wife is Rebecca (LinkedIn linkedin.com/in/rebecca-example); she runs the barn.",
    "Their daughter Nora lives in Indianapolis with her husband; LinkedIn linkedin.com/in/nora-example.",
    "Imogene lives in Indianapolis with her husband; LinkedIn linkedin.com/in/someone-example.",  # was held in r4
    "Alex's old account x.com/janeexample is private now.",                                       # was held in r4
    "Alex's daughter is on LinkedIn at linkedin.com/in/jane-doe-test.",
    "His son is on tiktok.com/@sontest.",
])
def test_r5_owner_family_and_work_profiles_ship(text):
    assert ex.classify(text, "user_profile", "aggressive") == "work", text


@pytest.mark.parametrize("text", [
    "Off the record: Rebecca's LinkedIn is linkedin.com/in/rebecca-example.",
    "Between us, his sister's Instagram is instagram.com/sister.example.",
    "Confidential: the CTO's personal page is facebook.com/cto.example.",
])
def test_r5_explicit_private_marks_still_hold_profiles(text):
    assert ex.classify(text, "user_profile", "aggressive") == "personal", text


def test_r5_personal_label_handle_still_held():
    assert ex.classify("Alex's personal YouTube handle is @alexexample.", "user_profile", "aggressive") == "personal-account"
    # an explicit "personal" label right before a profile URL holds too, even for Alex (Alex's 14 Dec rule on personal handles)
    assert ex.classify("Alex's personal feed is x.com/alextest_home.", "user_profile", "aggressive") == "personal-account"
    # the cue must come from the text, not from the handle inside the URL
    assert ex.classify("His Facebook is facebook.com/alex.test.99.", "user_profile", "aggressive") == "personal-account"


@pytest.mark.parametrize("text", [
    "Card last four 4444 is the backup.",
    "Uber uses the card whose last four digits are 4444.",
    "The debit card ending in 9876 is for groceries.",
])
def test_r5_plain_card_last_four_held(text):
    assert ex.classify(text, "user_profile", "aggressive") == "finance", text


@pytest.mark.parametrize("text", [
    "The quarter ending 2026 closes the deal.",
    "Review the last four slides before the call.",
    "The order ending in 1234 shipped.",
    "Use the card layout for the last four slides.",
])
def test_r5_last_four_near_misses_ship(text):
    assert ex.classify(text, "user_profile", "aggressive") == "work", text


@pytest.mark.parametrize("text", [
    "Verified on 10 Dec by reading each archive back in one pass: md5 over the compressed bytes, gzip/tar integrity.",
    "Do a second pass: check every footer.",
    "Token Factory is described in the 12 November letter as less than a year after launch.",
    "Token Factory metrics are in Delta 2.",
])
def test_r5_false_secret_holds_ship(text):
    assert ex.secret_reasons(text) == [], text


@pytest.mark.parametrize("text", [
    "WiFi pass: Tr0ub4dor9x",
    "pass: hunter22x",
    "the wifi password is sunshine",
    "The API token is abc123xyz.",
    "password is hunter2",
    "Token Factory login password is Qz8vLm2pXr",
    # r6 (Astrid): widened with the leak forms
    "The guest wifi password is sparkling and it changes monthly.",
    "same pass: Zq8!vT4#mWx2",
    "this pass: K9#pLm2$Qr7",
    "final pass: Hx7#2kLq!m9",
    "second pass: s3cr3t!x9",
    "The router password is glowing.",
    "Wifi password: shimmering then join the guest network.",
    "Here's the login for the bank portal: alexb / Wq7#pLx9",
])
def test_r5_real_secrets_still_held(text):
    assert ex.secret_reasons(text), text



# ------------------------------------------------------------------ round 6 (Astrid's r5 re-check)
@pytest.mark.parametrize("text", [
    "The guest wifi password is sparkling and it changes monthly.",   # (a) -ing word straight after "password is"
    "same pass: Zq8!vT4#mWx2",                                        # (b) step words before "pass:" but a secret value
    "this pass: K9#pLm2$Qr7",
    "final pass: Hx7#2kLq!m9",
])
def test_r6_four_leaks_held(text):
    assert ex.secret_reasons(text), text


@pytest.mark.parametrize("text", [
    "Token Factory is described in the 12 November letter as less than a year after launch.",
    "Token Factory is approaching a multi-hundred-million dollar run rate.",
    "Verified in one pass: md5 over the compressed bytes.",
    "Do a final pass: check footers and fonts.",
    "Here's the login flow for the demo: SSO / Okta.",
    "Password: required then click next.",
])
def test_r6_false_holds_still_ship(text):
    assert ex.secret_reasons(text) == [], text


@pytest.mark.parametrize("text", [
    "Alex's neighbour Jane posts at instagram.com/jane.example.",
    "Alex's friend Jane is on instagram.com/jane.example.",
    "Alex met Jane at the gym; she posts at instagram.com/jane.example.",
    "They met at a board game cafe; her Instagram is instagram.com/jane.example.",
    "She lost her contacts at the gym; her Instagram is instagram.com/jane.example.",
])
def test_r6_private_people_profiles_held(text):
    assert ex.classify(text, "user_profile", "aggressive") == "personal-account", text


@pytest.mark.parametrize("text", [
    "Alex's LinkedIn is linkedin.com/in/alex-example.",
    "Alex Blackwood's full name is Alexander Blackwood II, and his LinkedIn profile is https://www.linkedin.com/in/alex-example/.",
    "His daughter Nora says her Instagram is instagram.com/nora.example.",
    "Alex's wife is Rebecca (LinkedIn linkedin.com/in/rebecca-example); she runs the barn.",
    "Our client's CTO is on linkedin.com/in/cto-example.",
    "Sam Example (LinkedIn https://www.linkedin.com/in/sam-example/) is the security contact for the AI standard.",
    "Priya, our account manager at Acme, is linkedin.com/in/priya-example.",
])
def test_r6_owner_family_and_work_profiles_still_ship(text):
    assert ex.classify(text, "user_profile", "aggressive") == "work", text


# ------------------------------------------------------------------ round 7 (Astrid's r6 re-check, last round)
@pytest.mark.parametrize("text", [
    # item 1: the name skip no longer covers a brand name between the cue word and "is"
    "Password Netflix is sparkling for the whole house.",
    "The API token Stripe Prod is glittering and lives in the vault.",
    "The wifi password Guest Network is shimmering this week.",
    # item 2: new clause-end words after the value
    "Password for Alex is shining until he changes it.",
    "The router password is glowing every day.",
    "The password is marmalade since March.",
    "The pin is brightly when asked.",
    "The password is velvety unless reset.",
    "The password is sunbeam after lunch.",
    "The password is moonlit before noon.",
    "The password is cobblestone each week.",
    "The password is lanternfish for now.",
    # item 3: one newline after the colon, and a dash / en dash / em dash in place of the colon
    "Here's the login for the bank portal:\nalex.b / Wq3!zRt8#pL\n",
    "Here's the login for the bank portal \u2014 alex.n / Wq3!zRt8#pL",
    "Here's the login for the bank portal \u2013 alex.n / Wq3!zRt8#pL",
    "Here's the login for the bank portal - alex.n / Wq3!zRt8#pL",
    "Here are the creds:\n  alex.n / Wq3!zRt8#pL",
])
def test_r7_secret_leaks_held(text):
    assert ex.secret_reasons(text), text


@pytest.mark.parametrize("text", [
    # item 1: the two skip cases Astrid kept
    "Token Factory is described in the 12 November letter as less than a year after launch.",
    "Token Factory is approaching a multi-hundred-million dollar run rate.",
    "We visited the Token Factory is described in their deck.",
    "The Token Factory is shining this year.",
    # item 4: a slash path names where the login lives
    "Here are the credentials: vault / kv/team/bank-portal",
    "Here's the login: vault / secret/data/bank-portal/",
    # item 3 must not reach across two blank lines or a plain dash phrase
    "Here's the sign-in page - see the wiki / docs",
    # item 2: process words still ship ("rotated" is a process word, not a value; see CHANGED-TESTS round 7)
    "The password is rotated every quarter.",
    "The token for GitHub is rotated every quarter.",
    "Password reset is required every 90 days.",
])
def test_r7_false_holds_ship(text):
    assert ex.secret_reasons(text) == [], text


@pytest.mark.parametrize("text", [
    "Here's the login: vault / Wq3/zR!8x",          # a slash inside a real secret still holds
    "Here's the login for the bank portal: alexb / Wq7#pLx9",
])
def test_r7_slash_secret_still_held(text):
    assert ex.secret_reasons(text), text


@pytest.mark.parametrize("text", [
    # item 5: the scan stops at ";" and at ", who ...," clauses
    "Alex's wife introduced him to Jane; her Instagram is instagram.com/janetestw.",
    "Jane, who babysits Alex's kids, posts at instagram.com/janetestk.",
    "Jane, whose son plays with Alex's kids, posts at instagram.com/janetestk2.",
    "Jane, who is a friend of Alex's wife, posts at instagram.com/janef.",
    "Alex's colleague mentioned Jane; she is on instagram.com/janec2.",
    # item 6: a role after the URL counts only when tied to us or the account
    "Jane (instagram.com/janetestr) was a client of Alex's dentist.",
    "Jane (instagram.com/janeg) is a client of the gym.",
    "Jane (instagram.com/janeh) is a customer of her sister's bakery.",
])
def test_r7_private_people_profiles_held(text):
    assert ex.classify(text, "user_profile", "aggressive") == "personal-account", text


@pytest.mark.parametrize("text", [
    "Jane, who is Alex's sister, posts at instagram.com/janes.",
    "Jane, who is our client, posts at linkedin.com/in/janec.",
    "Jane (instagram.com/janem) is our client.",
    "Jane (linkedin.com/in/janecto) is the client's CTO.",
    "linkedin.com/in/cto-test is the CTO of the client.",
    "Sam Example (LinkedIn https://www.linkedin.com/in/sam-example/) is the security contact for the AI standard.",
    "Bernard Example (LinkedIn https://www.linkedin.com/in/bernard-example/) is both the owner and the security contact of Contoso's AI working group.",
    "Alex and Rebecca have four children: Imogene (oldest; lives in Indianapolis with her husband Gordon; LinkedIn linkedin.com/in/imogene-example), Sebastian.",
    "Alex Blackwood's wife is Rebecca (LinkedIn linkedin.com/in/rebecca-example); she runs the barn.",
])
def test_r7_family_and_tied_work_profiles_ship(text):
    assert ex.classify(text, "user_profile", "aggressive") == "work", text


@pytest.mark.parametrize("text, want", [
    ("Nora lives in Indianapolis with her husband; Instagram: instagram.com/nora-example.", "work"),
    ("Nora is Alex's daughter; LinkedIn linkedin.com/in/nora-example2.", "work"),
    ("Alex's sister mentioned Jane; she posts at instagram.com/janex.", "personal-account"),
])
def test_r7_semicolon_bare_label_keeps_subject(text, want):
    assert ex.classify(text, "user_profile", "aggressive") == want, text
