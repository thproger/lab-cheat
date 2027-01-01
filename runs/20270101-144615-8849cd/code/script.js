const cards = [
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

const playerNameElement = document.getElementById("player-name");
const playerHeading = document.getElementById("player-heading");
const playerScoreElement = document.getElementById("player-score");
const computerScoreElement = document.getElementById("computer-score");
const roundElement = document.getElementById("round-number");
const playerCardsElement = document.getElementById("player-cards");
const computerCardsElement = document.getElementById("computer-cards");
const statusElement = document.getElementById("status");
const playButton = document.getElementById("play-button");
const restartButton = document.getElementById("restart-button");

let playerName = "Гравець";
let playerScore = 0;
let computerScore = 0;
let round = 0;

function askForName() {
  while (true) {
    const answer = window.prompt("Введіть ваше ім’я (від 1 до 30 символів):");

    if (answer === null) {
      return "Гравець";
    }

    const name = answer.trim();
    if (name.length >= 1 && name.length <= 30) {
      return name;
    }

    window.alert("Ім’я має містити від 1 до 30 символів.");
  }
}

function getRandomCard() {
  const index = Math.floor(Math.random() * cards.length);
  return cards[index];
}

function showCard(container, card) {
  const cardElement = document.createElement("div");
  cardElement.className = "card";

  const nameElement = document.createElement("span");
  nameElement.className = "card-name";
  nameElement.textContent = card.name;

  const pointsElement = document.createElement("span");
  pointsElement.className = "card-points";
  pointsElement.textContent = card.points + " оч.";

  cardElement.append(nameElement, pointsElement);
  container.appendChild(cardElement);

  // Змінюємо стилі елемента безпосередньо через JavaScript.
  cardElement.style.transform = "translateY(-4px)";
  cardElement.style.borderColor = "#b9e2c2";
}

function playRound() {
  if (round >= 3) {
    return;
  }

  round += 1;
  const playerCard = getRandomCard();
  const computerCard = getRandomCard();

  playerScore += playerCard.points;
  computerScore += computerCard.points;

  showCard(playerCardsElement, playerCard);
  showCard(computerCardsElement, computerCard);

  playerScoreElement.textContent = playerScore;
  computerScoreElement.textContent = computerScore;
  roundElement.textContent = round;
  statusElement.textContent = "Раунд " + round + ": ви отримали «" + playerCard.name + "», комп’ютер — «" + computerCard.name + "».";

  if (round === 3) {
    finishGame();
  }
}

function finishGame() {
  playButton.disabled = true;
  playButton.textContent = "Гру завершено";
  restartButton.hidden = false;

  if (playerScore > computerScore) {
    statusElement.textContent = "Перемогли ви, " + playerName + "! Фінальний рахунок: " + playerScore + " : " + computerScore + ".";
    statusElement.style.color = "#b9e2c2";
  } else if (computerScore > playerScore) {
    statusElement.textContent = "Переміг комп’ютер. Фінальний рахунок: " + playerScore + " : " + computerScore + ".";
    statusElement.style.color = "#ffd1c9";
  } else {
    statusElement.textContent = "Нічия! Фінальний рахунок: " + playerScore + " : " + computerScore + ".";
    statusElement.style.color = "#ffe6a8";
  }
}

function startNewGame() {
  playerScore = 0;
  computerScore = 0;
  round = 0;
  playerCardsElement.replaceChildren();
  computerCardsElement.replaceChildren();
  playerScoreElement.textContent = "0";
  computerScoreElement.textContent = "0";
  roundElement.textContent = "0";
  statusElement.textContent = "Натисніть кнопку, щоб розпочати перший раунд.";
  statusElement.style.color = "";
  playButton.disabled = false;
  playButton.textContent = "Зіграти раунд";
  restartButton.hidden = true;
}

playerName = askForName();
playerNameElement.textContent = playerName;
playerHeading.textContent = "Карти гравця: " + playerName;
playButton.addEventListener("click", playRound);
restartButton.addEventListener("click", startNewGame);
