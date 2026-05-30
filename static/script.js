/* ===================================================
   MODAL PREMIUM – Apertura y cierre con animación
=================================================== */

const modal = document.getElementById("orderModal");
const dishInput = document.getElementById("dishInput");
const scheduleDone = document.getElementById("scheduleDone");

function openModal(name) {
    modal.classList.remove("fadeOut");
    modal.classList.add("active");
    dishInput.value = name;
}

function closeModal() {
    modal.classList.add("fadeOut");
    setTimeout(() => {
        modal.classList.remove("active");
    }, 20);
}

document.querySelectorAll("[data-close]").forEach(el => {
    el.addEventListener("click", closeModal);
});

document.addEventListener("keydown", e => {
    if (e.key === "Escape") closeModal();
});

/* Botón “Listo” */
scheduleDone.addEventListener("click", () => {
    document.getElementById("scheduleInput").blur();
});
