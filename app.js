const form = document.querySelector("#patientForm");
const patientId = document.querySelector("#patientId");
const recordsBody = document.querySelector("#recordsBody");
const rowTemplate = document.querySelector("#rowTemplate");
const emptyState = document.querySelector("#emptyState");
const recordCount = document.querySelector("#recordCount");
const saveButton = document.querySelector("#saveButton");
const resetButton = document.querySelector("#resetButton");
const refreshButton = document.querySelector("#refreshButton");
const remarks = document.querySelector("#remarks");

let records = [];

const fields = {
  full_name: document.querySelector("#fullName"),
  date_of_birth: document.querySelector("#dateOfBirth"),
  email: document.querySelector("#email"),
  glucose: document.querySelector("#glucose"),
  haemoglobin: document.querySelector("#haemoglobin"),
  cholesterol: document.querySelector("#cholesterol"),
};

function clearErrors() {
  document.querySelectorAll("[data-error]").forEach((node) => {
    node.textContent = "";
  });
}

function setErrors(errors = {}) {
  clearErrors();
  Object.entries(errors).forEach(([field, message]) => {
    const node = document.querySelector(`[data-error="${field}"]`);
    if (node) {
      node.textContent = message;
    }
  });
}

function readForm() {
  return {
    full_name: fields.full_name.value.trim(),
    date_of_birth: fields.date_of_birth.value,
    email: fields.email.value.trim(),
    glucose: fields.glucose.value,
    haemoglobin: fields.haemoglobin.value,
    cholesterol: fields.cholesterol.value,
  };
}

function resetForm() {
  form.reset();
  patientId.value = "";
  remarks.value = "";
  saveButton.textContent = "Save Record";
  clearErrors();
}

function renderRecords() {
  recordsBody.textContent = "";
  recordCount.textContent = `${records.length} ${records.length === 1 ? "record" : "records"}`;
  emptyState.classList.toggle("visible", records.length === 0);

  records.forEach((record) => {
    const row = rowTemplate.content.firstElementChild.cloneNode(true);
    row.dataset.id = record.id;

    Object.keys(record).forEach((key) => {
      const cell = row.querySelector(`[data-cell="${key}"]`);
      if (cell) {
        cell.textContent = record[key];
      }
    });

    row.querySelector('[data-action="edit"]').addEventListener("click", () => editRecord(record));
    row.querySelector('[data-action="delete"]').addEventListener("click", () => deleteRecord(record));
    recordsBody.append(row);
  });
}

async function loadRecords() {
  const response = await fetch("/api/patients");
  records = await response.json();
  renderRecords();
}

async function saveRecord(event) {
  event.preventDefault();
  setErrors();
  saveButton.disabled = true;
  saveButton.textContent = "Generating...";

  const id = patientId.value;
  const url = id ? `/api/patients/${id}` : "/api/patients";
  const method = id ? "PUT" : "POST";

  try {
    const response = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(readForm()),
    });
    const payload = await response.json();

    if (!response.ok) {
      setErrors(payload.errors || {});
      if (payload.error) {
        remarks.value = payload.error;
      }
      return;
    }

    remarks.value = payload.remarks;
    await loadRecords();
    patientId.value = payload.id;
    saveButton.textContent = "Update Record";
  } finally {
    saveButton.disabled = false;
    if (!patientId.value) {
      saveButton.textContent = "Save Record";
    }
  }
}

function editRecord(record) {
  patientId.value = record.id;
  fields.full_name.value = record.full_name;
  fields.date_of_birth.value = record.date_of_birth;
  fields.email.value = record.email;
  fields.glucose.value = record.glucose;
  fields.haemoglobin.value = record.haemoglobin;
  fields.cholesterol.value = record.cholesterol;
  remarks.value = record.remarks;
  saveButton.textContent = "Update Record";
  clearErrors();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function deleteRecord(record) {
  const confirmed = window.confirm(`Delete ${record.full_name}'s record?`);
  if (!confirmed) {
    return;
  }

  await fetch(`/api/patients/${record.id}`, { method: "DELETE" });
  if (patientId.value === String(record.id)) {
    resetForm();
  }
  await loadRecords();
}

form.addEventListener("submit", saveRecord);
resetButton.addEventListener("click", resetForm);
refreshButton.addEventListener("click", loadRecords);

loadRecords();
