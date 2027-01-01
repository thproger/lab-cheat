"use strict";

const CARDS = [
  { name: "6", value: 6 },
  { name: "7", value: 7 },
  { name: "8", value: 8 },
  { name: "9", value: 9 },
  { name: "10", value: 10 },
  { name: "Валет", value: 2 },
  { name: "Дама", value: 3 },
  { name: "Король", value: 4 },
  { name: "Туз", value: 11 }
];

const TOTAL_ROUNDS = 3;
const playerNameElement = document.getElementById("player-name");
const playerScoreElement = document.getElementById("player-score");
const computerScoreElement = document.getElementById("computer-score");
const roundLabelElement = document.getElementById("round-label");
const progressBar = document.getElementById("progress-bar");
const roundsElement = document.getElementById("rounds");
const emptyState = document.getElementById("empty-state");
const dealButton = document.getElementById("deal-button");
const resetButton = document.getElementById("reset-button");
const resultElement = document.getElementById("result");
const resultTitle = document.getElementById("result-title");
const resultMessage = document.getElementById("result-message");
const resultIcon = document.getElementById("result-icon");

let playerName = "Гравець";
let round = 0;
let playerTotal = 0;
let computerTotal = 0;

function requestPlayerName() {
  while (true) {
    const enteredName = window.prompt("Введіть ваше ім’я:", "Гравець");

    if (enteredName === null) {
      return "Гравець";
    }

    const cleanedName = enteredName.trim().replace(/\s+/g, " ");
    if (cleanedName.length > 0 && cleanedName.length <= 24) {
      return cleanedName;
    }

    window.alert("Ім’я має містити від 1 до 24 символів. Спробуйте ще раз.");
  }
}

function drawCard() {
  return CARDS[Math.floor(Math.random() * CARDS.length)];
}

function createCardElement(card, roundNumber, isPlayerCard) {
  const article = document.createElement("article");
  article.className = `round-card${isPlayerCard ? " player-card" : ""}`;

  const details = document.createElement("div");
  const roundLabel = document.createElement("span");
  roundLabel.className = "card-round";
  roundLabel.textContent = `Раунд ${roundNumber}`;

  const cardName = document.createElement("span");
  cardName.className = "card-name";
  cardName.textContent = card.name;

  const value = document.createElement("span");
  value.className = "card-value";
  value.textContent = String(card.value);
  value.setAttribute("aria-label", `${card.value} очок`);

  details.append(roundLabel, cardName);
  article.append(details, value);
  return article;
}

function finishGame() {
  dealButton.disabled = true;
  resetButton.hidden = false;
  resultElement.hidden = false;

  if (playerTotal > computerTotal) {
    resultTitle.textContent = `${playerName}, ви перемогли!`;
    resultMessage.textContent = `Ваш рахунок — ${playerTotal}, рахунок комп’ютера — ${computerTotal}.`;
    resultIcon.textContent = "★";
    resultElement.style.borderColor = "rgba(98, 224, 176, 0.65)";
  } else if (playerTotal < computerTotal) {
    resultTitle.textContent = "Цього разу переміг комп’ютер";
    resultMessage.textContent = `Ваш рахунок — ${playerTotal}, рахунок комп’ютера — ${computerTotal}. Спробуйте ще раз!`;
    resultIcon.textContent = "♠";
    resultElement.style.borderColor = "rgba(242, 200, 121, 0.42)";
  } else {
    resultTitle.textContent = "Нічия!";
    resultMessage.textContent = `У вас обох по ${playerTotal} очок.`;
    resultIcon.textContent = "◇";
    resultElement.style.borderColor = "rgba(242, 200, 121, 0.65)";
  }
}

function dealRound() {
  if (round >= TOTAL_ROUNDS) return;

  round += 1;
  const playerCard = drawCard();
  const computerCard = drawCard();
  playerTotal += playerCard.value;
  computerTotal += computerCard.value;

  if (round === 1) {
    emptyState.remove();
  }

  const row = document.createElement("div");
  row.className = "round-row";
  row.append(
    createCardElement(playerCard, round, true),
    createCardElement(computerCard, round, false)
  );
  roundsElement.append(row);

  playerScoreElement.textContent = String(playerTotal);
  computerScoreElement.textContent = String(computerTotal);
  progressBar.style.width = `${(round / TOTAL_ROUNDS) * 100}%`;

  if (round < TOTAL_ROUNDS) {
    roundLabelElement.textContent = `Раунд ${round + 1} із ${TOTAL_ROUNDS}`;
  } else {
    roundLabelElement.textContent = "Гру завершено";
    finishGame();
  }
}

function resetGame() {
  round = 0;
  playerTotal = 0;
  computerTotal = 0;
  playerScoreElement.textContent = "0";
  computerScoreElement.textContent = "0";
  roundLabelElement.textContent = `Раунд 1 із ${TOTAL_ROUNDS}`;
  progressBar.style.width = "0%";
  roundsElement.replaceChildren();
  roundsElement.append(emptyState);
  resultElement.hidden = true;
  dealButton.disabled = false;
  resetButton.hidden = true;
}

window.addEventListener("DOMContentLoaded", () => {
  playerName = requestPlayerName();
  playerNameElement.textContent = playerName;
  dealButton.addEventListener("click", dealRound);
  resetButton.addEventListener("click", resetGame);
});
ط