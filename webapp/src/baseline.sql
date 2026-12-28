-- Curo's database as Curodav 5.9.0 left it (its migrations 1 to 189, folded into one start; decisions D38).
-- A new installation starts from this; every later change is a numbered migration in migrations.py.

CREATE TABLE events (
    uid TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    start_at TEXT,
    end_at TEXT,
    all_day INTEGER NOT NULL DEFAULT 0,
    location TEXT,
    meeting_url TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    recurrence TEXT,
    exdates_json TEXT NOT NULL DEFAULT '[]',
    reminders_json TEXT NOT NULL DEFAULT '[]',
    -- 1.6 ("Generalized recurrence and the non-working-day policy"): any
    -- recurring event -- not just a Schedule class meeting -- can specify
    -- how it behaves on non-working days. A holiday calendar (see
    -- `schedule_holidays` above) is deliberately a *different* kind of
    -- constraint from a weekend exclusion (open-priority.md: "A public
    -- holiday and a weekend are deliberately different kinds of
    -- constraints even though both may cause an occurrence to be
    -- skipped"), so these are three independent fields, not one enum:
    -- `holiday_calendar` (a calendar_name from schedule_holidays, or NULL
    -- = respects no calendar), `exclude_saturday`/`exclude_sunday`
    -- (independent booleans -- an event can exclude one weekend day, both,
    -- or neither, regardless of its holiday_calendar setting). Applied at
    -- *read* time by `recurrence_expand.expand_events` (never materialized
    -- into `exdates_json`), same "don't store derived values" rule as
    -- everywhere else in this app -- changing a holiday calendar's dates
    -- or an event's policy takes effect immediately, with no "regenerate"
    -- step required.
    holiday_calendar TEXT,
    exclude_saturday INTEGER NOT NULL DEFAULT 0,
    exclude_sunday INTEGER NOT NULL DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
, deleted_at TEXT, series_uid TEXT);
CREATE TABLE tasks (
    uid TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    start_at TEXT,
    due_at TEXT,
    -- 1.1 (virtual & derived states, plans/open-priority.md § Virtual &
    -- derived states) introduced Importance/Urgency as two explicit 1..3
    -- axes, replacing the old WebDAV `priority` concept. A later rework
    -- (side work, see this file's `_drop_column` calls below) removed the
    -- explicit axes' per-task columns, replacing them with a purely
    -- computed derivation (src/derived_state.py) from label rules +
    -- temporal state; that whole feature is since removed outright (no
    -- longer something this app offers). The old `priority` column stays
    -- physically on disk for pre-1.1 databases but is no longer
    -- referenced by app code.
    priority INTEGER,
    status TEXT NOT NULL DEFAULT 'active',
    progress REAL,
    -- 1.2 (task model, plans/open-priority.md § Subtask model -- the open
    -- conflict, resolved): the parent-task/subtask hierarchy is removed;
    -- tasks are flat, independent units of work (the outcome/parent
    -- aggregation is reproduced by a project label plus its tasks, and
    -- multiple work sessions on one task are work allocations in 1.4, not
    -- child tasks). The old `parent_uid` column stays physically on disk
    -- for pre-1.2 databases but is no longer referenced by app code --
    -- same "never force-drop old data" convention as the old `priority`
    -- column above. The idx_tasks_parent index was likewise removed from
    -- SCHEMA_SQL for new databases (an existing database keeps its own).
    parent_uid TEXT,
    recurrence TEXT,
    exdates_json TEXT NOT NULL DEFAULT '[]',
    -- 2026-08-29 (STATE.md backlog item 3): the same non-working-day
    -- policy as `events` (see that CREATE TABLE's own comment) -- only
    -- meaningful for a recurring task, read by habit_heatmap.
    -- excluded_dates_in_range/streaks, not recurrence_expand.
    holiday_calendar TEXT,
    exclude_saturday INTEGER NOT NULL DEFAULT 0,
    exclude_sunday INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT,
    -- 2026-08-08: only meaningful for a habit-labeled task (see
    -- task_habit_settings/task_completions.value above) -- how many
    -- check-ins a day counts as "done" (1 = plain checkbox, >1 = a
    -- number-stepper habit like "glasses of water"). Harmless default for
    -- every ordinary task, which never reads it.
    target_per_day REAL NOT NULL DEFAULT 1,
    created_at TEXT,
    updated_at TEXT
, deleted_at TEXT, timeline_lane INTEGER, habits_per_period INTEGER, habit_unit TEXT, habit_kind TEXT, is_habit INTEGER NOT NULL DEFAULT 0, reminder_time TEXT, habit_icon TEXT, habit_color TEXT, reminders_json TEXT NOT NULL DEFAULT '[]');
CREATE TABLE contacts (
    uid TEXT PRIMARY KEY,
    full_name TEXT NOT NULL DEFAULT '',
    title TEXT,
    org TEXT,
    phone TEXT,
    email TEXT,
    address TEXT,
    notes TEXT,
    -- Photo, added 2026-07-31 -- base64-encoded image bytes + the format
    -- ("JPEG"/"PNG"/...), round-tripped through the vCard PHOTO property
    -- (vcard_rows.py) rather than stored as a local file, so a photo
    -- uploaded here actually syncs to every other CardDAV client (phone,
    -- desktop) instead of being a web-app-only attachment.
    photo_b64 TEXT,
    photo_type TEXT,
    created_at TEXT,
    updated_at TEXT
, deleted_at TEXT, photo_version TEXT, pseudonym TEXT, role TEXT, birthday TEXT, archived_at TEXT, is_draft INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL DEFAULT 'person', org_uid TEXT);
CREATE TABLE contact_phones (
    uid TEXT PRIMARY KEY,
    contact_uid TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'Other',
    value TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE contact_emails (
    uid TEXT PRIMARY KEY,
    contact_uid TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'Other',
    value TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE contact_websites (
    uid TEXT PRIMARY KEY,
    contact_uid TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'Other',
    url TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE contact_addresses (
    uid TEXT PRIMARY KEY,
    contact_uid TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'Other',
    po_box TEXT NOT NULL DEFAULT '',
    extended TEXT NOT NULL DEFAULT '',
    street TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT '',
    region TEXT NOT NULL DEFAULT '',
    postal_code TEXT NOT NULL DEFAULT '',
    country TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE contact_social_profiles (
    uid TEXT PRIMARY KEY,
    contact_uid TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'Other',
    value TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE task_checklist_items (
    uid TEXT PRIMARY KEY,
    task_uid TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE event_task_relations (
    event_uid TEXT NOT NULL,
    task_uid TEXT NOT NULL,
    created_at TEXT,
    is_work_allocation INTEGER NOT NULL DEFAULT 0,
    kind TEXT, hours_estimate REAL, difficulty TEXT, own_title INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (event_uid, task_uid)
);
CREATE INDEX idx_event_task_relations_task ON event_task_relations(task_uid);
CREATE TABLE object_labels (
    object_type TEXT NOT NULL,
    object_id TEXT NOT NULL,
    label_name TEXT NOT NULL,
    PRIMARY KEY (object_type, object_id, label_name)
);
CREATE INDEX idx_object_labels_lookup ON object_labels(object_type, label_name);
CREATE INDEX idx_object_labels_object ON object_labels(object_type, object_id);
CREATE TABLE object_contacts (
    object_type TEXT NOT NULL,
    object_id TEXT NOT NULL,
    contact_uid TEXT NOT NULL,
    PRIMARY KEY (object_type, object_id, contact_uid)
);
CREATE INDEX idx_object_contacts_contact ON object_contacts(contact_uid);
CREATE TABLE label_config (
    name TEXT PRIMARY KEY,
    color TEXT NOT NULL DEFAULT 'blue',
    icon TEXT,
    description TEXT,
    parent_name TEXT,
    label_group TEXT,
    generate_space INTEGER NOT NULL DEFAULT 0,
    dashboard_preset_json TEXT,
    -- 2026-08-09: a short alias (max 5 characters) for a label, used as a
    -- Space's display text in the nav rail (base.html) and accepted as a
    -- synonym wherever a label name is typed/saved (see
    -- set_object_labels). Optional -- a label without one just uses its
    -- full name everywhere.
    abbreviation TEXT,
    -- 1.1 (virtual & derived states, plans/open-priority.md § Virtual &
    -- derived states) added these two columns as label behavior rules
    -- feeding the Importance/Urgency effective-value derivation. That
    -- whole feature is since removed outright (no longer something this
    -- app offers) -- app code no longer reads or writes either column.
    -- Both stay physically on disk, unused, same "never force-drop old
    -- data" convention as every other removed column in this file.
    importance INTEGER,
    urgency_threshold_days INTEGER,
    -- 1.3 (Project-enabled label stack, plans/open-priority.md § Project-
    -- enabled label stack): a project is not a separate entity, it's a
    -- label with `is_project=1` plus a bounded period (`start_date`/
    -- `end_date`, ISO 'YYYY-MM-DD') and a lifecycle. Unlike
    -- generate_space (a display toggle), is_project changes what the
    -- label *means* -- see project_label_for's 1.3 note for how this
    -- supersedes the old "any non-Space label is the project" heuristic.
    -- `archived_at` is the one persisted lifecycle fact (the user's
    -- explicit confirmation that the project is finished, per the "end
    -- date does not silently archive it" rule) -- Open/Pending/Pending
    -- Archiving are all computed at read time from archived_at + task
    -- completion + end_date, see project_status() below, not stored,
    -- because they're derived from data that changes underneath the
    -- label (tasks completing) the same way Importance/Urgency are.
    is_project INTEGER NOT NULL DEFAULT 0,
    start_date TEXT,
    end_date TEXT,
    archived_at TEXT,
    created_at TEXT,
    -- 2026-09-25 (labels-as-modules, plans/ui-cleanup-2026-09.md item 4,
    -- slice a): generic per-label module fields that replace the Space/
    -- Project special cases. Written and backfilled here; the UI still
    -- reads generate_space/is_project until slices b-d switch it over
    -- (see _mirror_legacy_module_fields for the interim sync).
    -- `label_group` (above) is the group, plain text -- Peter's call,
    -- 2026-09-25: groups are text, not labels. `archived_at` (above) is
    -- the archive flag; `start_date` is kept on disk but not used any more.
    sidebar_pin INTEGER NOT NULL DEFAULT 0,
    widget_pin INTEGER NOT NULL DEFAULT 0,
    has_deadline INTEGER NOT NULL DEFAULT 0,
    deadline_date TEXT,
    has_dashboard INTEGER NOT NULL DEFAULT 0,
    page_type TEXT NOT NULL DEFAULT 'sections',
    agenda_widget INTEGER NOT NULL DEFAULT 1,
    tasks_widget INTEGER NOT NULL DEFAULT 1,
    contacts_widget INTEGER NOT NULL DEFAULT 1,
    notebook_widget INTEGER NOT NULL DEFAULT 1
, auto_labels TEXT, managed_by TEXT, code TEXT NOT NULL DEFAULT '');
CREATE INDEX idx_events_start ON events(start_at);
CREATE INDEX idx_tasks_status ON tasks(status);
CREATE INDEX idx_tasks_due ON tasks(due_at);
CREATE INDEX idx_contacts_name ON contacts(full_name);
CREATE INDEX idx_checklist_task ON task_checklist_items(task_uid);
CREATE INDEX idx_contact_phones_contact ON contact_phones(contact_uid);
CREATE INDEX idx_contact_emails_contact ON contact_emails(contact_uid);
CREATE INDEX idx_contact_websites_contact ON contact_websites(contact_uid);
CREATE INDEX idx_contact_addresses_contact ON contact_addresses(contact_uid);
CREATE INDEX idx_contact_social_profiles_contact ON contact_social_profiles(contact_uid);
CREATE TABLE schedule_holidays (
    uid TEXT PRIMARY KEY,
    calendar_name TEXT NOT NULL DEFAULT 'Default',
    label TEXT NOT NULL DEFAULT '',
    date_from TEXT NOT NULL,
    date_to TEXT NOT NULL
);
CREATE TABLE habits (
    uid TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    color TEXT NOT NULL DEFAULT 'blue',
    icon TEXT,
    target_per_day REAL NOT NULL DEFAULT 1,
    archived_at TEXT,
    -- 2026-08-29 (STATE.md backlog item 3): same non-working-day policy as
    -- `tasks`/`events` above -- always applies (a habit is implicitly
    -- daily, no RRULE to gate on).
    holiday_calendar TEXT,
    exclude_saturday INTEGER NOT NULL DEFAULT 0,
    exclude_sunday INTEGER NOT NULL DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE habit_entries (
    uid TEXT PRIMARY KEY,
    habit_uid TEXT NOT NULL,
    date TEXT NOT NULL,
    value REAL NOT NULL DEFAULT 1,
    note TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE UNIQUE INDEX idx_habit_entries_habit_date ON habit_entries(habit_uid, date);
CREATE INDEX idx_habit_entries_habit ON habit_entries(habit_uid);
CREATE TABLE task_completions (
    task_uid TEXT NOT NULL,
    due_date TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    -- 2026-08-08: habit-tracked tasks (see the "habit label" feature,
    -- routers/tasks.py's habits_view) need the same "1 = done, or a real
    -- quantity for a target>1 habit" value habit_entries.value already
    -- has -- a plain recurring task's own checkbox-only completion still
    -- always writes 1 here, so this is purely additive.
    value REAL NOT NULL DEFAULT 1,
    -- 2026-09-24 (habits H3): optional day note; also added to existing
    -- databases via _ensure_column in init_schema.
    note TEXT,
    PRIMARY KEY (task_uid, due_date)
);
CREATE TABLE push_subscriptions (
    endpoint TEXT PRIMARY KEY,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    user_agent TEXT,
    created_at TEXT,
    last_ok_at TEXT
);
CREATE TABLE push_sent (
    key TEXT PRIMARY KEY,
    sent_at TEXT NOT NULL
);
CREATE TABLE habit_pauses (
    uid TEXT PRIMARY KEY,
    task_uid TEXT,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    created_at TEXT
);
CREATE INDEX idx_habit_pauses_task ON habit_pauses(task_uid);
CREATE TABLE label_groups (
    name TEXT PRIMARY KEY COLLATE NOCASE,
    icon TEXT,
    color TEXT NOT NULL DEFAULT 'gray',
    created_at TEXT,
    page_type TEXT NOT NULL DEFAULT 'sections'
, sidebar_show INTEGER NOT NULL DEFAULT 1, sidebar_order INTEGER NOT NULL DEFAULT 0, sidebar_kind TEXT NOT NULL DEFAULT 'shelves');
CREATE TABLE task_habit_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    habit_label TEXT NOT NULL DEFAULT 'Habit'
);
CREATE TABLE notebook_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    sidebar_layout TEXT NOT NULL DEFAULT 'stacked'
);
CREATE TABLE dashboard_widgets (
    uid TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    title TEXT,
    config_json TEXT NOT NULL DEFAULT '{}',
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
, group_uid TEXT, label_name TEXT);
CREATE INDEX idx_dashboard_widgets_position ON dashboard_widgets(position);
CREATE TABLE app_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE published_lists (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    label_filter_json TEXT NOT NULL,
    radicale_collection_path TEXT NOT NULL UNIQUE,
    sync_direction TEXT NOT NULL DEFAULT 'read_only',
    last_materialized_at TEXT,
    created_at TEXT
, visibility TEXT NOT NULL DEFAULT 'private', public_token TEXT, contact_name_field TEXT NOT NULL DEFAULT 'full_name');
CREATE TABLE event_occurrence_overrides (
    uid TEXT PRIMARY KEY,
    master_uid TEXT NOT NULL,
    occurrence_date TEXT NOT NULL,
    cancelled INTEGER NOT NULL DEFAULT 0,
    start_at TEXT,
    end_at TEXT,
    title TEXT,
    location TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX idx_event_occurrence_overrides_master ON event_occurrence_overrides(master_uid);
CREATE TABLE time_blocks (
    uid TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('sleep', 'leisure', 'work')),
    label TEXT NOT NULL DEFAULT '',
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    days TEXT NOT NULL DEFAULT ''
);
CREATE INDEX idx_time_blocks_kind ON time_blocks(kind);
CREATE TABLE time_allocations (
    uid TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('work', 'leisure', 'sleep', 'transport')),
    day TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    aim TEXT NOT NULL DEFAULT '',
    rule_uid TEXT,
    skipped INTEGER NOT NULL DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX idx_time_allocations_day ON time_allocations(day);
CREATE UNIQUE INDEX idx_time_allocations_rule_day ON time_allocations(rule_uid, day) WHERE rule_uid IS NOT NULL;
CREATE TABLE time_allocation_tasks (
    allocation_uid TEXT NOT NULL,
    task_uid TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (allocation_uid, task_uid)
);
CREATE INDEX idx_time_allocation_tasks_task ON time_allocation_tasks(task_uid);
CREATE TABLE field_versions (
    entity_type TEXT NOT NULL,
    entity_uid TEXT NOT NULL,
    field_name TEXT NOT NULL,
    hlc_physical INTEGER NOT NULL,
    hlc_logical INTEGER NOT NULL,
    hlc_device_id TEXT NOT NULL,
    PRIMARY KEY (entity_type, entity_uid, field_name)
);
CREATE INDEX idx_field_versions_hlc ON field_versions(hlc_physical, hlc_logical, hlc_device_id);
CREATE TABLE sync_devices (
    device_id TEXT PRIMARY KEY,
    last_pushed_physical INTEGER,
    last_pushed_logical INTEGER,
    last_pushed_device_id TEXT,
    last_pulled_physical INTEGER,
    last_pulled_logical INTEGER,
    last_pulled_device_id TEXT,
    last_seen_at TEXT
);
CREATE TABLE sync_applied_ops (
    op_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_uid TEXT NOT NULL,
    result_json TEXT NOT NULL,
    applied_at TEXT
);
CREATE TABLE sync_conflicts (
    id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_uid TEXT NOT NULL,
    field_name TEXT NOT NULL,
    losing_value TEXT,
    losing_hlc TEXT NOT NULL,
    winning_hlc TEXT NOT NULL,
    created_at TEXT,
    resolved_at TEXT
);
CREATE INDEX idx_sync_conflicts_unresolved ON sync_conflicts(resolved_at);
CREATE TABLE label_aliases (
    alias TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    created_at TEXT
);
CREATE TABLE notebook_documents (
    uid TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    document_type TEXT NOT NULL DEFAULT 'full',
    note_type TEXT NOT NULL DEFAULT '',
    is_template INTEGER NOT NULL DEFAULT 0,
    created_at TEXT,
    updated_at TEXT,
    journal_week TEXT NOT NULL DEFAULT '',
    pinned INTEGER NOT NULL DEFAULT 0
, content_md TEXT NOT NULL DEFAULT '');
CREATE TABLE note_refs (
    note_uid TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    target TEXT NOT NULL,
    PRIMARY KEY (note_uid, kind, name)
);
CREATE INDEX idx_note_refs_target ON note_refs(kind, target);
CREATE TABLE notebook_properties (
    uid TEXT PRIMARY KEY,
    notebook_uid TEXT NOT NULL,
    key TEXT NOT NULL DEFAULT '',
    value TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE INDEX idx_notebook_properties_notebook ON notebook_properties(notebook_uid);
CREATE TABLE notebook_field_config (
    uid TEXT PRIMARY KEY,
    key TEXT NOT NULL DEFAULT '',
    label TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL DEFAULT 'text',
    default_value TEXT,
    position REAL NOT NULL DEFAULT 0,
    builtin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE notebook_field_options (
    uid TEXT PRIMARY KEY,
    field_uid TEXT NOT NULL,
    value TEXT NOT NULL DEFAULT '',
    color TEXT,
    icon TEXT,
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT
);
CREATE INDEX idx_notebook_field_options_field ON notebook_field_options(field_uid);
CREATE TABLE notebook_citations (
    notebook_uid TEXT NOT NULL,
    citation_uid TEXT NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT, edition_uid TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (notebook_uid, citation_uid)
);
CREATE INDEX idx_notebook_citations_notebook ON notebook_citations(notebook_uid);
CREATE INDEX idx_notebook_citations_citation ON notebook_citations(citation_uid);
CREATE TABLE glossary_terms (
    uid TEXT PRIMARY KEY,
    term TEXT NOT NULL DEFAULT '',
    definition TEXT NOT NULL DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    kind TEXT NOT NULL DEFAULT 'Term',
    aliases_json TEXT NOT NULL DEFAULT '[]',
    wiki_uid TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT ''
);
CREATE TABLE entry_subjects (
    name TEXT PRIMARY KEY,
    color TEXT NOT NULL DEFAULT 'teal'
);
CREATE TABLE entry_kind_fields (
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (kind, name)
);
CREATE TABLE entry_kinds (
    name TEXT PRIMARY KEY,
    icon TEXT NOT NULL DEFAULT 'tag',
    color TEXT NOT NULL DEFAULT 'teal',
    position REAL NOT NULL DEFAULT 0,
    match_mode TEXT NOT NULL DEFAULT 'relative'
);
CREATE TABLE glossary_term_sections (
    uid TEXT PRIMARY KEY,
    term_uid TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL DEFAULT 0
);
CREATE INDEX idx_glossary_term_sections_term ON glossary_term_sections(term_uid);
CREATE TABLE notebook_glossary_terms (
    notebook_uid TEXT NOT NULL,
    term_uid TEXT NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT,
    auto INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (notebook_uid, term_uid)
);
CREATE INDEX idx_notebook_glossary_terms_notebook ON notebook_glossary_terms(notebook_uid);
CREATE INDEX idx_notebook_glossary_terms_term ON notebook_glossary_terms(term_uid);
CREATE TABLE notebook_glossary_excluded_terms (
    notebook_uid TEXT NOT NULL,
    term_uid TEXT NOT NULL,
    created_at TEXT,
    PRIMARY KEY (notebook_uid, term_uid)
);
CREATE TABLE glossary_term_references (
    term_uid TEXT NOT NULL,
    ref_type TEXT NOT NULL,
    ref_uid TEXT NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT,
    page_start TEXT NOT NULL DEFAULT '',
    page_end TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (term_uid, ref_type, ref_uid)
);
CREATE INDEX idx_glossary_term_references_term ON glossary_term_references(term_uid);
CREATE TABLE glossary_section_refs (
    term_uid TEXT NOT NULL,
    section_key TEXT NOT NULL,
    citation_uid TEXT NOT NULL,
    page_start TEXT NOT NULL DEFAULT '',
    page_end TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (term_uid, section_key)
);
CREATE TABLE notebook_links (
    source_uid TEXT NOT NULL,
    target_uid TEXT NOT NULL,
    created_at TEXT,
    PRIMARY KEY (source_uid, target_uid)
);
CREATE TABLE notebook_images (
    id TEXT PRIMARY KEY,
    mime TEXT NOT NULL,
    data BLOB NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE notebook_image_refs (
    doc_uid TEXT NOT NULL,
    image_id TEXT NOT NULL,
    PRIMARY KEY (doc_uid, image_id)
);
CREATE INDEX idx_notebook_image_refs_image ON notebook_image_refs(image_id);
CREATE INDEX idx_notebook_links_source ON notebook_links(source_uid);
CREATE INDEX idx_notebook_links_target ON notebook_links(target_uid);
CREATE TABLE citations (
    uid TEXT PRIMARY KEY,
    type TEXT NOT NULL DEFAULT 'book',
    title TEXT NOT NULL DEFAULT '',
    authors_json TEXT NOT NULL DEFAULT '[]',
    year TEXT NOT NULL DEFAULT '',
    container_title TEXT NOT NULL DEFAULT '',
    doi TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    subtitle TEXT NOT NULL DEFAULT '',
    edition TEXT NOT NULL DEFAULT '',
    volume TEXT NOT NULL DEFAULT '',
    issue TEXT NOT NULL DEFAULT '',
    pages TEXT NOT NULL DEFAULT '',
    publisher TEXT NOT NULL DEFAULT '',
    place TEXT NOT NULL DEFAULT '',
    isbn TEXT NOT NULL DEFAULT '',
    issn TEXT NOT NULL DEFAULT '',
    accessed TEXT NOT NULL DEFAULT '',
    institution TEXT NOT NULL DEFAULT '',
    degree TEXT NOT NULL DEFAULT '',
    editors TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT ''
, status TEXT NOT NULL DEFAULT '', keywords_json TEXT NOT NULL DEFAULT '[]', progress INTEGER NOT NULL DEFAULT 0, progress_total INTEGER NOT NULL DEFAULT 0, season INTEGER NOT NULL DEFAULT 0, started_on TEXT NOT NULL DEFAULT '', finished_on TEXT NOT NULL DEFAULT '', repeats INTEGER NOT NULL DEFAULT 0, score REAL, summary TEXT NOT NULL DEFAULT '', cover_fetched TEXT NOT NULL DEFAULT '', cover_custom TEXT NOT NULL DEFAULT '', external_json TEXT NOT NULL DEFAULT '{}', series TEXT NOT NULL DEFAULT '', space TEXT NOT NULL DEFAULT '', genres_json TEXT NOT NULL DEFAULT '[]');
CREATE INDEX idx_habits_archived ON habits(archived_at);
CREATE INDEX idx_task_completions_task ON task_completions(task_uid);
CREATE TABLE finance_accounts (
    uid TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    abbreviation TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL DEFAULT 'bank',
    currency TEXT NOT NULL DEFAULT 'USD',
    opening_balance INTEGER NOT NULL DEFAULT 0,
    opening_date TEXT NOT NULL,
    created_at TEXT
, color TEXT NOT NULL DEFAULT '', closed_at TEXT, goal INTEGER, credit_limit INTEGER);
CREATE TABLE finance_transactions (
    uid TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    account_uid TEXT NOT NULL,
    to_account_uid TEXT,
    type TEXT NOT NULL,
    amount INTEGER NOT NULL,
    created_at TEXT
, to_amount INTEGER);
CREATE INDEX idx_finance_transactions_date ON finance_transactions(date);
CREATE INDEX idx_finance_transactions_account ON finance_transactions(account_uid);
CREATE TABLE finance_scheduled (
    uid TEXT PRIMARY KEY,
    date TEXT,
    description TEXT NOT NULL DEFAULT '',
    account_uid TEXT NOT NULL,
    to_account_uid TEXT,
    type TEXT NOT NULL,
    amount INTEGER NOT NULL,
    recurrence TEXT,
    task_uid TEXT,
    label TEXT NOT NULL DEFAULT '',
    created_at TEXT
);
CREATE INDEX idx_finance_scheduled_task ON finance_scheduled(task_uid);
CREATE TABLE event_series (uid TEXT PRIMARY KEY, rule TEXT NOT NULL, anchor TEXT NOT NULL, extended_until TEXT, holiday_calendar TEXT, exclude_saturday INTEGER NOT NULL DEFAULT 0, exclude_sunday INTEGER NOT NULL DEFAULT 0);
CREATE INDEX idx_events_series ON events(series_uid);
CREATE TABLE perf_daily (day TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0, total_ms REAL NOT NULL DEFAULT 0, max_ms REAL NOT NULL DEFAULT 0, slow INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (day, kind, name));
CREATE TABLE notebook_folder_readmes (label_name TEXT PRIMARY KEY, body TEXT NOT NULL DEFAULT '', updated_at TEXT);
CREATE TABLE "legacy_label_tags" (
    name TEXT PRIMARY KEY COLLATE NOCASE,
    label_name TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT 'gray',
    icon TEXT NOT NULL DEFAULT '',
    created_at TEXT
);
CREATE TABLE "legacy_object_tags" (
    object_type TEXT NOT NULL,
    object_id TEXT NOT NULL,
    tag_name TEXT NOT NULL COLLATE NOCASE,
    PRIMARY KEY (object_type, object_id, tag_name)
);
CREATE INDEX idx_object_tags_tag ON "legacy_object_tags"(tag_name, object_type);
CREATE TABLE university_semesters (
            uid TEXT PRIMARY KEY,
            shelf_name TEXT NOT NULL,
            name TEXT NOT NULL,
            start_date TEXT,
            end_date TEXT,
            class_end_date TEXT,
            exam_start TEXT,
            exam_end TEXT,
            created_at TEXT
        , holiday_calendar TEXT, credits_target REAL);
CREATE TABLE university_topics (
            uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            number INTEGER NOT NULL,
            title TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'lecture',
            importance INTEGER NOT NULL DEFAULT 0
        );
CREATE INDEX idx_university_topics_discipline ON university_topics(semester_uid, discipline_tag, number);
CREATE TABLE university_topic_classes (
            topic_uid TEXT NOT NULL,
            event_uid TEXT NOT NULL,
            PRIMARY KEY (topic_uid, event_uid)
        );
CREATE INDEX idx_university_topic_classes_event ON university_topic_classes(event_uid);
CREATE TABLE university_slots (
            series_uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'lecture',
            weeks TEXT NOT NULL DEFAULT 'all'
        , continues TEXT);
CREATE TABLE university_readings (
            task_uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            author TEXT,
            citation_id TEXT
        , locator TEXT, category TEXT, notes TEXT);
CREATE TABLE login_sessions (sid TEXT PRIMARY KEY, created_at TEXT NOT NULL);
CREATE TABLE university_sheet (
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            key TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            value TEXT NOT NULL DEFAULT '',
            position REAL NOT NULL DEFAULT 0,
            PRIMARY KEY (semester_uid, discipline_tag, key)
        );
CREATE INDEX idx_citations_title ON citations(title COLLATE NOCASE, uid);
CREATE INDEX idx_citations_doi ON citations(doi) WHERE doi != '';
CREATE INDEX idx_citations_isbn ON citations(isbn) WHERE isbn != '';
CREATE TABLE university_milestones (
            uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            way_id TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            day TEXT NOT NULL DEFAULT '',
            start TEXT NOT NULL DEFAULT '',
            end TEXT NOT NULL DEFAULT '',
            location TEXT NOT NULL DEFAULT '',
            due TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            event_uid TEXT,
            task_uid TEXT,
            position INTEGER NOT NULL DEFAULT 0
        , end_day TEXT NOT NULL DEFAULT '');
CREATE INDEX idx_university_milestones_discipline ON university_milestones(semester_uid, discipline_tag);
CREATE TABLE citation_editions (
            uid TEXT PRIMARY KEY,
            citation_uid TEXT NOT NULL,
            edition TEXT NOT NULL DEFAULT '',
            year TEXT NOT NULL DEFAULT '',
            publisher TEXT NOT NULL DEFAULT '',
            place TEXT NOT NULL DEFAULT '',
            isbn TEXT NOT NULL DEFAULT '',
            doi TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL DEFAULT '',
            file_name TEXT NOT NULL DEFAULT '',
            file_label TEXT NOT NULL DEFAULT '',
            created_at TEXT
        , calibre_uuid TEXT NOT NULL DEFAULT '', calibre_formats TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT '');
CREATE INDEX idx_citation_editions_citation ON citation_editions(citation_uid);
CREATE VIRTUAL TABLE citations_fts USING fts5(title, authors, container_title, publisher, isbn, doi, note, keywords, editions, tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER citations_fts_insert AFTER INSERT ON citations BEGIN DELETE FROM citations_fts WHERE rowid = (SELECT rowid FROM citations WHERE uid = new.uid); INSERT INTO citations_fts(rowid, title, authors, container_title, publisher, isbn, doi, note, keywords, editions) SELECT c.rowid, c.title, coalesce((SELECT group_concat(coalesce(json_extract(value, '$.family'), '') || ' ' || coalesce(json_extract(value, '$.given'), ''), ' ') FROM json_each(c.authors_json)), ''), c.container_title, c.publisher, c.isbn, c.doi, c.note, c.keywords_json, coalesce((SELECT group_concat(e.edition || ' ' || e.year || ' ' || e.publisher || ' ' || e.place || ' ' || e.isbn || ' ' || e.doi, ' ') FROM citation_editions e WHERE e.citation_uid = c.uid), '') FROM citations c WHERE c.uid = new.uid; END;
CREATE TRIGGER citations_fts_update AFTER UPDATE ON citations BEGIN DELETE FROM citations_fts WHERE rowid = old.rowid; DELETE FROM citations_fts WHERE rowid = (SELECT rowid FROM citations WHERE uid = new.uid); INSERT INTO citations_fts(rowid, title, authors, container_title, publisher, isbn, doi, note, keywords, editions) SELECT c.rowid, c.title, coalesce((SELECT group_concat(coalesce(json_extract(value, '$.family'), '') || ' ' || coalesce(json_extract(value, '$.given'), ''), ' ') FROM json_each(c.authors_json)), ''), c.container_title, c.publisher, c.isbn, c.doi, c.note, c.keywords_json, coalesce((SELECT group_concat(e.edition || ' ' || e.year || ' ' || e.publisher || ' ' || e.place || ' ' || e.isbn || ' ' || e.doi, ' ') FROM citation_editions e WHERE e.citation_uid = c.uid), '') FROM citations c WHERE c.uid = new.uid; END;
CREATE TRIGGER citations_fts_delete AFTER DELETE ON citations BEGIN DELETE FROM citations_fts WHERE rowid = old.rowid; END;
CREATE TRIGGER citation_editions_fts_insert AFTER INSERT ON citation_editions BEGIN DELETE FROM citations_fts WHERE rowid = (SELECT rowid FROM citations WHERE uid = new.citation_uid); INSERT INTO citations_fts(rowid, title, authors, container_title, publisher, isbn, doi, note, keywords, editions) SELECT c.rowid, c.title, coalesce((SELECT group_concat(coalesce(json_extract(value, '$.family'), '') || ' ' || coalesce(json_extract(value, '$.given'), ''), ' ') FROM json_each(c.authors_json)), ''), c.container_title, c.publisher, c.isbn, c.doi, c.note, c.keywords_json, coalesce((SELECT group_concat(e.edition || ' ' || e.year || ' ' || e.publisher || ' ' || e.place || ' ' || e.isbn || ' ' || e.doi, ' ') FROM citation_editions e WHERE e.citation_uid = c.uid), '') FROM citations c WHERE c.uid = new.citation_uid; END;
CREATE TRIGGER citation_editions_fts_update AFTER UPDATE ON citation_editions BEGIN DELETE FROM citations_fts WHERE rowid = (SELECT rowid FROM citations WHERE uid = new.citation_uid); INSERT INTO citations_fts(rowid, title, authors, container_title, publisher, isbn, doi, note, keywords, editions) SELECT c.rowid, c.title, coalesce((SELECT group_concat(coalesce(json_extract(value, '$.family'), '') || ' ' || coalesce(json_extract(value, '$.given'), ''), ' ') FROM json_each(c.authors_json)), ''), c.container_title, c.publisher, c.isbn, c.doi, c.note, c.keywords_json, coalesce((SELECT group_concat(e.edition || ' ' || e.year || ' ' || e.publisher || ' ' || e.place || ' ' || e.isbn || ' ' || e.doi, ' ') FROM citation_editions e WHERE e.citation_uid = c.uid), '') FROM citations c WHERE c.uid = new.citation_uid; END;
CREATE TRIGGER citation_editions_fts_delete AFTER DELETE ON citation_editions BEGIN DELETE FROM citations_fts WHERE rowid = (SELECT rowid FROM citations WHERE uid = old.citation_uid); INSERT INTO citations_fts(rowid, title, authors, container_title, publisher, isbn, doi, note, keywords, editions) SELECT c.rowid, c.title, coalesce((SELECT group_concat(coalesce(json_extract(value, '$.family'), '') || ' ' || coalesce(json_extract(value, '$.given'), ''), ' ') FROM json_each(c.authors_json)), ''), c.container_title, c.publisher, c.isbn, c.doi, c.note, c.keywords_json, coalesce((SELECT group_concat(e.edition || ' ' || e.year || ' ' || e.publisher || ' ' || e.place || ' ' || e.isbn || ' ' || e.doi, ' ') FROM citation_editions e WHERE e.citation_uid = c.uid), '') FROM citations c WHERE c.uid = old.citation_uid; END;
CREATE INDEX idx_citations_status ON citations(status, type);
CREATE TABLE media_kinds (
            uid TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            icon TEXT NOT NULL DEFAULT 'folder',
            verb TEXT NOT NULL DEFAULT 'read',
            unit TEXT NOT NULL DEFAULT 'none',
            position REAL NOT NULL DEFAULT 0,
            created_at TEXT
        );
CREATE TABLE rating_criteria (
            uid TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            weight REAL NOT NULL DEFAULT 1,
            kinds_json TEXT NOT NULL DEFAULT '[]',
            position REAL NOT NULL DEFAULT 0,
            created_at TEXT
        );
CREATE TABLE citation_ratings (
            citation_uid TEXT NOT NULL,
            criterion_uid TEXT NOT NULL,
            value REAL NOT NULL,
            PRIMARY KEY (citation_uid, criterion_uid)
        );
CREATE INDEX idx_citation_editions_calibre ON citation_editions(calibre_uuid) WHERE calibre_uuid != '';
CREATE TABLE media_progress_log (
            citation_uid TEXT NOT NULL,
            day TEXT NOT NULL,
            delta INTEGER NOT NULL DEFAULT 0,
            progress INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (citation_uid, day)
        );
CREATE TABLE university_attendance (
            event_uid TEXT PRIMARY KEY,
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            status TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        , kind TEXT NOT NULL DEFAULT '', original_start TEXT NOT NULL DEFAULT '', original_end TEXT NOT NULL DEFAULT '', moved_start TEXT NOT NULL DEFAULT '', moved_end TEXT NOT NULL DEFAULT '');
CREATE INDEX idx_university_attendance_discipline ON university_attendance(semester_uid, discipline_tag);
CREATE TABLE university_grades (
            semester_uid TEXT NOT NULL,
            discipline_tag TEXT NOT NULL,
            item_id TEXT NOT NULL,
            grade REAL NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (semester_uid, discipline_tag, item_id)
        );
CREATE VIRTUAL TABLE tasks_fts USING fts5(title, body, tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER tasks_fts_insert AFTER INSERT ON tasks BEGIN INSERT INTO tasks_fts(rowid, title, body) VALUES (new.rowid, new.title, new.description); END;
CREATE TRIGGER tasks_fts_delete AFTER DELETE ON tasks BEGIN DELETE FROM tasks_fts WHERE rowid = old.rowid; END;
CREATE TRIGGER tasks_fts_update AFTER UPDATE ON tasks BEGIN DELETE FROM tasks_fts WHERE rowid = old.rowid; INSERT INTO tasks_fts(rowid, title, body) VALUES (new.rowid, new.title, new.description); END;
CREATE VIRTUAL TABLE events_fts USING fts5(title, body, tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER events_fts_insert AFTER INSERT ON events BEGIN INSERT INTO events_fts(rowid, title, body) VALUES (new.rowid, new.title, coalesce(new.description, '') || ' ' || coalesce(new.location, '')); END;
CREATE TRIGGER events_fts_delete AFTER DELETE ON events BEGIN DELETE FROM events_fts WHERE rowid = old.rowid; END;
CREATE TRIGGER events_fts_update AFTER UPDATE ON events BEGIN DELETE FROM events_fts WHERE rowid = old.rowid; INSERT INTO events_fts(rowid, title, body) VALUES (new.rowid, new.title, coalesce(new.description, '') || ' ' || coalesce(new.location, '')); END;
CREATE VIRTUAL TABLE contacts_fts USING fts5(title, body, tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER contacts_fts_insert AFTER INSERT ON contacts BEGIN INSERT INTO contacts_fts(rowid, title, body) VALUES (new.rowid, new.full_name, coalesce(new.org, '') || ' ' || coalesce(new.title, '') || ' ' || coalesce(new.pseudonym, '') || ' ' || coalesce(new.role, '') || ' ' || coalesce(new.notes, '')); END;
CREATE TRIGGER contacts_fts_delete AFTER DELETE ON contacts BEGIN DELETE FROM contacts_fts WHERE rowid = old.rowid; END;
CREATE TRIGGER contacts_fts_update AFTER UPDATE ON contacts BEGIN DELETE FROM contacts_fts WHERE rowid = old.rowid; INSERT INTO contacts_fts(rowid, title, body) VALUES (new.rowid, new.full_name, coalesce(new.org, '') || ' ' || coalesce(new.title, '') || ' ' || coalesce(new.pseudonym, '') || ' ' || coalesce(new.role, '') || ' ' || coalesce(new.notes, '')); END;
CREATE VIRTUAL TABLE entries_fts USING fts5(title, body, tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER entries_fts_insert AFTER INSERT ON glossary_terms BEGIN INSERT INTO entries_fts(rowid, title, body) VALUES (new.rowid, new.term, new.definition || ' ' || coalesce((SELECT group_concat(value, ' ') FROM json_each(new.aliases_json)), '')); END;
CREATE TRIGGER entries_fts_delete AFTER DELETE ON glossary_terms BEGIN DELETE FROM entries_fts WHERE rowid = old.rowid; END;
CREATE TRIGGER entries_fts_update AFTER UPDATE ON glossary_terms BEGIN DELETE FROM entries_fts WHERE rowid = old.rowid; INSERT INTO entries_fts(rowid, title, body) VALUES (new.rowid, new.term, new.definition || ' ' || coalesce((SELECT group_concat(value, ' ') FROM json_each(new.aliases_json)), '')); END;
CREATE VIRTUAL TABLE notes_fts USING fts5(uid UNINDEXED, title, body, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE notes_fts_pending (uid TEXT PRIMARY KEY);
CREATE TRIGGER notes_fts_insert AFTER INSERT ON notebook_documents BEGIN INSERT INTO notes_fts_pending(uid) SELECT new.uid WHERE NOT EXISTS (SELECT 1 FROM notes_fts_pending WHERE uid = new.uid); END;
CREATE TRIGGER notes_fts_delete AFTER DELETE ON notebook_documents BEGIN DELETE FROM notes_fts WHERE uid = old.uid; DELETE FROM notes_fts_pending WHERE uid = old.uid; END;
CREATE TABLE api_tokens (
    uid TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'personal',
    client_id TEXT NOT NULL DEFAULT '',
    scopes TEXT NOT NULL DEFAULT 'read',
    resource TEXT NOT NULL DEFAULT '',
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT,
    refresh_hash TEXT UNIQUE,
    refresh_expires_at TEXT,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    revoked_at TEXT
);
CREATE TABLE oauth_clients (
    client_id TEXT PRIMARY KEY,
    client_name TEXT NOT NULL DEFAULT '',
    redirect_uris_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE TABLE oauth_codes (
    code_hash TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    redirect_uri TEXT NOT NULL,
    code_challenge TEXT NOT NULL,
    scopes TEXT NOT NULL,
    resource TEXT NOT NULL DEFAULT '',
    expires_at TEXT NOT NULL
);
CREATE TABLE oauth_spent_refresh (
    refresh_hash TEXT PRIMARY KEY,
    token_uid TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE api_activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    token_uid TEXT NOT NULL,
    surface TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT ''
);
CREATE TABLE note_versions (
    uid TEXT PRIMARY KEY,
    note_uid TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    content_md TEXT NOT NULL DEFAULT '',
    refs TEXT NOT NULL DEFAULT '[]',
    revision TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    token_uid TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX idx_note_versions_note ON note_versions(note_uid, created_at);
CREATE TABLE api_changes (
    uid TEXT PRIMARY KEY,
    at TEXT NOT NULL,
    token_uid TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    tool TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    scope_kind TEXT NOT NULL,
    scope_key TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    undone_at TEXT,
    undoes TEXT NOT NULL DEFAULT ''
);
CREATE INDEX idx_api_changes_at ON api_changes(at);
CREATE TABLE book_annotations (
            uid TEXT PRIMARY KEY,
            citation_uid TEXT NOT NULL,
            section INTEGER NOT NULL DEFAULT 0,
            quote TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        , cfi TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT 'yellow');
CREATE INDEX idx_book_annotations_citation ON book_annotations(citation_uid, section);
CREATE TABLE book_reading_state (
            citation_uid TEXT PRIMARY KEY,
            cfi TEXT NOT NULL DEFAULT '',
            fraction REAL NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        );
CREATE TABLE book_bookmarks (
            uid TEXT PRIMARY KEY,
            citation_uid TEXT NOT NULL,
            section INTEGER NOT NULL DEFAULT 0,
            cfi TEXT NOT NULL DEFAULT '',
            label TEXT NOT NULL DEFAULT '',
            fraction REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
CREATE INDEX idx_book_bookmarks_citation ON book_bookmarks(citation_uid);
CREATE TABLE book_reading_time (
            citation_uid TEXT NOT NULL,
            day TEXT NOT NULL,
            seconds INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (citation_uid, day)
        );
CREATE TABLE object_spaces (
    object_type TEXT NOT NULL,
    object_id TEXT NOT NULL,
    space TEXT NOT NULL COLLATE NOCASE,
    PRIMARY KEY (object_type, object_id)
);
CREATE INDEX idx_object_spaces_space ON object_spaces(space, object_type);
CREATE TABLE citation_handles (handle TEXT PRIMARY KEY COLLATE NOCASE, citation_uid TEXT NOT NULL, edition_uid TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, UNIQUE (citation_uid, edition_uid));
CREATE TABLE book_highlight_notes (citation_uid TEXT PRIMARY KEY, notebook_uid TEXT NOT NULL, automatic INTEGER NOT NULL DEFAULT 1);
CREATE TABLE book_highlight_blocks (annotation_uid TEXT PRIMARY KEY, notebook_uid TEXT NOT NULL, block_ids TEXT NOT NULL);
CREATE TABLE book_highlight_optout (citation_uid TEXT PRIMARY KEY);
CREATE TABLE feed_sources (
            uid TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            site_url TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            keyword TEXT NOT NULL DEFAULT '',
            importance TEXT NOT NULL DEFAULT 'medium',
            keep_limit INTEGER NOT NULL DEFAULT 200,
            etag TEXT NOT NULL DEFAULT '',
            last_modified TEXT NOT NULL DEFAULT '',
            last_fetch TEXT NOT NULL DEFAULT '',
            next_fetch TEXT NOT NULL DEFAULT '',
            interval_min INTEGER NOT NULL DEFAULT 60,
            failures INTEGER NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            deleted_at TEXT NOT NULL DEFAULT ''
        , kind TEXT NOT NULL DEFAULT 'articles', image_url TEXT NOT NULL DEFAULT '', author TEXT NOT NULL DEFAULT '', about TEXT NOT NULL DEFAULT '', track_uid TEXT NOT NULL DEFAULT '');
CREATE TABLE feed_items (
            uid TEXT PRIMARY KEY,
            source_uid TEXT NOT NULL,
            guid TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            link TEXT NOT NULL DEFAULT '',
            author TEXT NOT NULL DEFAULT '',
            published TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            is_read INTEGER NOT NULL DEFAULT 0,
            starred INTEGER NOT NULL DEFAULT 0,
            fetched_at TEXT NOT NULL, audio_url TEXT NOT NULL DEFAULT '', audio_type TEXT NOT NULL DEFAULT '', audio_bytes INTEGER NOT NULL DEFAULT 0, duration INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL DEFAULT 0, played INTEGER NOT NULL DEFAULT 0, heard_at TEXT NOT NULL DEFAULT '', seen INTEGER NOT NULL DEFAULT 0,
            UNIQUE (source_uid, guid)
        );
CREATE INDEX idx_feed_items_time ON feed_items(published DESC);
CREATE INDEX idx_feed_items_source ON feed_items(source_uid, is_read);
CREATE TABLE feed_links (
            uid TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            keywords TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            deleted_at TEXT NOT NULL DEFAULT '',
            cover TEXT NOT NULL DEFAULT '',
            position INTEGER NOT NULL DEFAULT 0,
            origin_uid TEXT NOT NULL DEFAULT ''
        );
CREATE INDEX idx_feed_items_heard ON feed_items(heard_at) WHERE heard_at != '';
CREATE TABLE file_tree (path TEXT PRIMARY KEY, source TEXT NOT NULL, uid TEXT NOT NULL DEFAULT '', digest TEXT NOT NULL);
CREATE TABLE note_files (uid TEXT PRIMARY KEY, path TEXT NOT NULL, inode INTEGER NOT NULL DEFAULT 0, file_digest TEXT NOT NULL DEFAULT '', doc_digest TEXT NOT NULL DEFAULT '');
CREATE TABLE sources (
    uid TEXT NOT NULL,
    edition TEXT NOT NULL DEFAULT '',
    handle TEXT NOT NULL COLLATE NOCASE,
    type TEXT NOT NULL DEFAULT 'book',
    title TEXT NOT NULL DEFAULT '',
    data_json TEXT NOT NULL DEFAULT '{}',
    plack_uid TEXT NOT NULL DEFAULT '',
    plack_edition TEXT NOT NULL DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    PRIMARY KEY (uid, edition)
);
CREATE UNIQUE INDEX idx_sources_handle ON sources(handle COLLATE NOCASE);
CREATE INDEX idx_sources_plack ON sources(plack_uid);
CREATE TABLE notifications (
            id INTEGER PRIMARY KEY,
            key TEXT UNIQUE,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            read_at TEXT
        );
CREATE INDEX notifications_unread ON notifications (read_at, id);
CREATE TABLE processes (
            id INTEGER PRIMARY KEY,
            ref TEXT NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'running',
            done INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL DEFAULT 0,
            note TEXT NOT NULL DEFAULT '',
            message TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL DEFAULT '',
            started_at TEXT NOT NULL,
            finished_at TEXT
        );
CREATE INDEX processes_state ON processes (state, id);
CREATE INDEX processes_ref ON processes (ref, state);
CREATE TABLE plack_collections (uid TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
        rules_json TEXT NOT NULL DEFAULT '', picture BLOB, picture_at TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, icon TEXT NOT NULL DEFAULT '');
CREATE TABLE plack_collection_entries (collection_uid TEXT NOT NULL, citation_uid TEXT NOT NULL,
        position INTEGER NOT NULL, PRIMARY KEY (collection_uid, citation_uid));
CREATE INDEX idx_plack_collection_entries_citation ON plack_collection_entries(citation_uid);
CREATE TABLE finance_limits (tag TEXT NOT NULL, currency TEXT NOT NULL, amount INTEGER NOT NULL, created_at TEXT, PRIMARY KEY (tag, currency));
CREATE INDEX contacts_org_uid ON contacts (org_uid);
CREATE TABLE notebook_json_archive (uid TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', content_json TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', archived_at TEXT NOT NULL);
CREATE TRIGGER notes_fts_update AFTER UPDATE OF title, content_md ON notebook_documents BEGIN INSERT INTO notes_fts_pending(uid) SELECT new.uid WHERE NOT EXISTS (SELECT 1 FROM notes_fts_pending WHERE uid = new.uid); END;
CREATE TABLE list_snapshots (list TEXT NOT NULL, cursor TEXT NOT NULL, made_at TEXT NOT NULL, hashes BLOB NOT NULL, PRIMARY KEY (list, cursor));
INSERT INTO entry_kinds (name, icon, color, position, match_mode) VALUES ('Term', 'tag', 'teal', 0.0, 'relative');
