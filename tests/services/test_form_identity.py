"""A filled form never gets a made-up patient: name, birth date, sex or age not in the visit or chart."""

from services import form_filler as ff
from services.form_filler import FormField, TEXT, drop_invented_identity, identity_unsupported

VISIT = ff.compose_source(
    title="Visit", note="Chest pain for three days. Takes metformin.",
    transcript="Doctor: What brings you in today? Patient: I have had chest pain for three days.")


def field(label):
    return FormField(name=label, kind=TEXT, label=label)


def test_made_up_patient_is_removed():
    # What the built-in model wrote on the sample form overnight
    values = {"Patient name": "Doe, John M.", "Date of birth": "13/10/2026", "Sex": "M",
              "Diagnosis": "Chest pain", "Medications": "Metformin"}
    fields = [field(label) for label in values]
    emptied = drop_invented_identity(fields, values, VISIT)
    assert emptied == ["Patient name", "Date of birth", "Sex"]
    assert values == {"Patient name": "", "Date of birth": "", "Sex": "",
                      "Diagnosis": "Chest pain", "Medications": "Metformin"}


def test_details_from_the_chart_are_kept():
    source = ff.compose_source(title="Jane Smith", patient="SMITH, JANE born 1971-04-02",
                               transcript="She has had chest pain for three days. She is 54.")
    assert not identity_unsupported(field("Patient name"), "Smith, Jane", source)
    assert not identity_unsupported(field("Date of birth"), "02/04/1971", source)
    assert not identity_unsupported(field("Date of birth"), "April 2, 1971", source)
    assert not identity_unsupported(field("Sex"), "F", source)        # "she" in the visit
    assert not identity_unsupported(field("Age"), "54", source)
    assert identity_unsupported(field("Age"), "45", source)
    assert identity_unsupported(field("Patient name"), "Smith, Janet", source)


def test_the_visit_date_is_not_a_birth_date():
    import datetime
    source = ff.compose_source(transcript="Chest pain for three days.", visit_date=datetime.date(2026, 12, 13))
    assert identity_unsupported(field("Date of birth"), "2026-12-13", source)


def test_placeholders_and_labels_are_not_answers():
    assert identity_unsupported(field("Patient Name"), "Patient Name", VISIT)
    assert identity_unsupported(field("Name"), "{{NAME}}", VISIT)


def test_other_fields_and_empty_answers_are_left_alone():
    assert not identity_unsupported(field("Diagnosis"), "Made-up diagnosis", VISIT)
    assert not identity_unsupported(field("Patient name"), "", VISIT)
