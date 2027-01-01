"use strict";

const CARD_VALUES = [
  { name: "6", points: 6 },
  { name: "7", points: 7 },
  { name: "8", points: 8 },
  { name: "9", points: 9 },
  { name: "10", points: 10 },
  { name: "Валет", points: 2 },
  { name: "Дама", points: 3 },
  { name: "Король", points: 4 },
  { name: "Туз", points: 11 }
];

const TOTAL_ROUNDS = 3;
const state = {
  playerName: "Гравець",
  round: 0,
  playerScore: 0,
  computerScore: 0,
  finished: false
};

const elements = {};

function askForPlayerName() {
  let name = window.prompt("Введіть ваше ім’я:", "Гравець");
  if (name === null) return "Гравець";

  name = name.trim();
  while (!name) {
    name = window.prompt("Ім’я не може бути порожнім. Введіть ваше ім’я:", "Гравець");
    if (name === null) return "Гравець";
    name = name.trim();
  }

  return name.slice(0, 24);
}

function randomCard() {
  return CARD_VALUES[Math.floor(Math.random() * CARD_VALUES.length)];
}

function addCard(container, card) {
  const cardElement = document.createElement("div");
  cardElement.className = "card";
  cardElement.setAttribute("aria-label", `${card.name}, ${card.points} очок`);

  const cardName = document.createElement("strong");
  cardName.textContent = card.name;
  const cardPoints = document.createElement("span");
  cardPoints.textContent = `${card.points} оч.`;

  cardElement.append(cardName, cardPoints);
  container.appendChild(cardElement);
}

function updateProgress() {
  const percent = (state.round / TOTAL_ROUNDS) * 100;
  elements.progressBar.style.width = `${percent}%`;
  elements.progressTrack.setAttribute("aria-valuenow", String(state.round));
  elements.roundNumber.textContent = String(state.round);
}

function playRound() {
  if (state.finished || state.round >= TOTAL_ROUNDS) return;

  const playerCard = randomCard();
  const computerCard = randomCard();
  state.playerScore += playerCard.points;
  state.computerScore += computerCard.points;
  state.round += 1;

  addCard(elements.playerCards, playerCard);
  addCard(elements.computerCards, computerCard);
  elements.playerScore.textContent = String(state.playerScore);
  elements.computerScore.textContent = String(state.computerScore);
  updateProgress();

  if (state.round === TOTAL_ROUNDS) {
    finishGame();
    return;
  }

  elements.status.textContent = `Раунд ${state.round}: ви отримали «${playerCard.name}» (${playerCard.points}), комп’ютер — «${computerCard.name}» (${computerCard.points}).`;
  elements.drawButton.textContent = "Наступний раунд";
}

function finishGame() {
  state.finished = true;
  elements.drawButton.disabled = true;
  elements.restartButton.hidden = false;
  elements.playerPanel.classList.remove("winner");
  elements.computerPanel.classList.remove("winner");

  if (state.playerScore > state.computerScore) {
    elements.playerPanel.classList.add("winner");
    elements.playerScore.style.color = "#7ee0b9";
    elements.status.textContent = `Гру завершено! Переміг гравець ${state.playerName} з рахунком ${state.playerScore}:${state.computerScore}.`;
  } else if (state.computerScore > state.playerScore) {
    elements.computerPanel.classList.add("winner");
    elements.computerScore.style.color = "#7ee0b9";
    elements.status.textContent = `Гру завершено! Переміг комп’ютер з рахунком ${state.computerScore}:${state.playerScore}.`;
  } else {
    elements.status.textContent = `Нічия! Обидва гравці набрали по ${state.playerScore} очок.`;
  }
}

function restartGame() {
  state.round = 0;
  state.playerScore = 0;
  state.computerScore = 0;
  state.finished = false;

  elements.playerCards.replaceChildren();
  elements.computerCards.replaceChildren();
  elements.playerScore.textContent = "0";
  elements.computerScore.textContent = "0";
  elements.playerScore.style.color = "";
  elements.computerScore.style.color = "";
  elements.playerPanel.classList.remove("winner");
  elements.computerPanel.classList.remove("winner");
  elements.status.textContent = "Натисніть кнопку, щоб почати нову гру.";
  elements.drawButton.textContent = "Роздати карти";
  elements.drawButton.disabled = false;
  elements.restartButton.hidden = true;
  updateProgress();
}

function initialize() {
  elements.roundNumber = document.getElementById("round-number");
  elements.progressBar = document.getElementById("progress-bar");
  elements.progressTrack = document.querySelector(".progress-track");
  elements.playerName = document.getElementById("player-name");
  elements.playerCards = document.getElementById("player-cards");
  elements.computerCards = document.getElementById("computer-cards");
  elements.playerScore = document.getElementById("player-score");
  elements.computerScore = document.getElementById("computer-score");
  elements.playerPanel = document.getElementById("player-panel");
  elements.computerPanel = document.getElementById("computer-panel");
  elements.status = document.getElementById("status");
  elements.drawButton = document.getElementById("draw-button");
  elements.restartButton = document.getElementById("restart-button");

  state.playerName = askForPlayerName();
  elements.playerName.textContent = state.playerName;
  elements.drawButton.addEventListener("click", playRound);
  elements.restartButton.addEventListener("click", restartGame);
  updateProgress();
}

document.addEventListener("DOMContentLoaded", initialize);
