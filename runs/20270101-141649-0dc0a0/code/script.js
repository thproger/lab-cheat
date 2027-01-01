const cardValues = [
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

const totalRounds = 3;
let currentRound = 0;
let playerScore = 0;
let computerScore = 0;

const playerNameElement = document.querySelector("#player-name");
const playerHeading = document.querySelector("#player-heading");
const playerCards = document.querySelector("#player-cards");
const computerCards = document.querySelector("#computer-cards");
const playerScoreElement = document.querySelector("#player-score");
const computerScoreElement = document.querySelector("#computer-score");
const roundInfo = document.querySelector("#round-info");
const gameMessage = document.querySelector("#game-message");
const drawButton = document.querySelector("#draw-button");

function askPlayerName() {
  while (true) {
    const answer = window.prompt("Введіть своє ім’я (до 24 символів):", "Олена");

    if (answer === null) {
      return "Гравець";
    }

    const name = answer.trim();
    if (name.length > 0 && name.length <= 24) {
      return name;
    }

    window.alert("Ім’я має містити від 1 до 24 символів.");
  }
}

function getRandomCard() {
  const index = Math.floor(Math.random() * cardValues.length);
  return cardValues[index];
}

function showCard(list, card) {
  const item = document.createElement("li");
  item.className = "card";
  item.innerHTML = `<strong>${card.name}</strong><span>${card.points} очк.</span>`;
  list.append(item);

  // Трохи підкреслюємо щойно роздану карту через inline-стиль.
  item.style.transform = "translateY(-3px)";
  window.setTimeout(() => {
    item.style.transform = "translateY(0)";
  }, 180);
}

function finishGame() {
  drawButton.disabled = true;
  roundInfo.textContent = "Гру завершено";

  if (playerScore > computerScore) {
    gameMessage.textContent = `${playerNameElement.textContent} переміг!`;
    gameMessage.style.color = "#21804a";
  } else if (computerScore > playerScore) {
    gameMessage.textContent = "Переміг комп’ютер.";
    gameMessage.style.color = "#b23b3b";
  } else {
    gameMessage.textContent = "Нічия!";
    gameMessage.style.color = "#3974c6";
  }
}

function playRound() {
  if (currentRound >= totalRounds) {
    return;
  }

  currentRound += 1;
  const playerCard = getRandomCard();
  const computerCard = getRandomCard();

  showCard(playerCards, playerCard);
  showCard(computerCards, computerCard);

  playerScore += playerCard.points;
  computerScore += computerCard.points;
  playerScoreElement.textContent = playerScore;
  computerScoreElement.textContent = computerScore;

  if (currentRound < totalRounds) {
    roundInfo.textContent = `Раунд ${currentRound + 1} з ${totalRounds}`;
    gameMessage.textContent = `Раунд ${currentRound}: ${playerCard.points} очок у вас, ${computerCard.points} у комп’ютера.`;
  } else {
    gameMessage.textContent = `Останній раунд: ${playerCard.points} очок у вас, ${computerCard.points} у комп’ютера.`;
    finishGame();
  }
}

const playerName = askPlayerName();
playerNameElement.textContent = playerName;
playerHeading.textContent = `Карти гравця: ${playerName}`;
drawButton.addEventListener("click", playRound);