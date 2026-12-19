/**
 * Student isolation role gate + training copy (PR B, Dec 19, 2026).
 *
 * Pure logic, CJS (chartMatch/displaySignal convention) so node --test
 * can pin it without a bundler.
 *
 * The wall: role "admin" is the operator. Everyone else signed in is
 * a student: they get the isolated per-student training panel (their
 * own ledger, 1 MNQ simulated) and NEVER the operator ExecutionPanel,
 * arm, flatten, or kill-switch controls. Unknown / missing roles fail
 * closed to student.
 */
"use strict";

const TRAINING_MODE_URL =
  "https://mrjosueayalaperez-dev.github.io/Mnqscalpstacks.-UNIVERSITY/training-mode.html";

function isOperator(user) {
  return !!user && user.role === "admin";
}

function isStudent(user) {
  return !!user && user.role !== "admin";
}

/** Operator execution surfaces render for the operator only. */
function canSeeOperatorControls(user) {
  return isOperator(user);
}

const COPY = {
  en: {
    title: "STUDENT TRAINING — YOUR OWN LEDGER",
    badge: "TRAINING ONLY · SIMULATED · 1 MNQ · NO BROKER",
    isolated:
      "Your training position and P&L are yours alone. This panel cannot arm, flatten, or kill the operator paper session, and no other student can see or touch your ledger.",
    buy: "BUY 1 MNQ (TRAINING)",
    sell: "SELL 1 MNQ (TRAINING)",
    close: "CLOSE MY POSITION",
    reset: "RESET MY TRAINING",
    flat: "FLAT — no training position",
    daily: "Session P&L",
    trades: "trades",
    limits: "Limits: 1 MNQ · max planned risk $369/trade · daily max loss $600",
    locked: "Daily max loss reached — entries locked. Reset your training to practice again.",
    ctaTitle: "New here? Start in M&Q University Training Mode",
    ctaBody:
      "Guided lessons and simulated charts first, then practice here in the real dashboard. Free, education only — no profit promises.",
    ctaButton: "OPEN TRAINING MODE →",
    ledger: "MY TRAINING LEDGER",
    ledgerEmpty: "No training trades yet. Your entries will appear here — only you can see them.",
    unavailable:
      "Training account unavailable right now. The dashboard and lessons still work; try again in a moment.",
    operatorOnly: "Operator execution is restricted to the account owner.",
  },
  es: {
    title: "ENTRENAMIENTO DEL ESTUDIANTE — TU PROPIO REGISTRO",
    badge: "SOLO ENTRENAMIENTO · SIMULADO · 1 MNQ · SIN BRÓKER",
    isolated:
      "Tu posición y tu P&L de entrenamiento son solo tuyos. Este panel no puede armar, cerrar todo ni activar el kill-switch de la sesión paper del operador, y ningún otro estudiante puede ver ni tocar tu registro.",
    buy: "COMPRAR 1 MNQ (ENTRENAMIENTO)",
    sell: "VENDER 1 MNQ (ENTRENAMIENTO)",
    close: "CERRAR MI POSICIÓN",
    reset: "REINICIAR MI ENTRENAMIENTO",
    flat: "SIN POSICIÓN — sin posición de entrenamiento",
    daily: "P&L de la sesión",
    trades: "operaciones",
    limits: "Límites: 1 MNQ · riesgo planificado máx. $369/operación · pérdida diaria máx. $600",
    locked: "Pérdida diaria máxima alcanzada — entradas bloqueadas. Reinicia tu entrenamiento para practicar de nuevo.",
    ctaTitle: "¿Nuevo aquí? Empieza en el Modo Entrenamiento de M&Q University",
    ctaBody:
      "Primero lecciones guiadas y gráficos simulados, luego practica aquí en el panel real. Gratis, solo educación — sin promesas de ganancias.",
    ctaButton: "ABRIR MODO ENTRENAMIENTO →",
    ledger: "MI REGISTRO DE ENTRENAMIENTO",
    ledgerEmpty: "Aún no hay operaciones de entrenamiento. Tus entradas aparecerán aquí — solo tú puedes verlas.",
    unavailable:
      "La cuenta de entrenamiento no está disponible ahora. El panel y las lecciones siguen funcionando; inténtalo en un momento.",
    operatorOnly: "La ejecución del operador está restringida al dueño de la cuenta.",
  },
};

function trainingCopy(lang) {
  return COPY[lang === "es" ? "es" : "en"];
}

module.exports = {
  TRAINING_MODE_URL,
  isOperator,
  isStudent,
  canSeeOperatorControls,
  trainingCopy,
  COPY,
};
