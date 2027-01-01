using System;

class Program
{
    static void Main()
    {
        int count = 5;
        System.Int32 score = 90;
        float temperature = 21.5f;
        System.Single distance = 12.3f;
        var courseName = "C#";

        double widenedCount = count;       // Неявне перетворення int у double
        int roundedScore = (int)score;     // Явне перетворення double у int

        Console.WriteLine("Приклади типів даних:");
        Console.WriteLine("int: {0}, System.Int32: {1}", count, score);
        Console.WriteLine("float: {0}, System.Single: {1}", temperature, distance);
        Console.WriteLine("var: {0}", courseName);
        Console.WriteLine("Неявне перетворення int у double: {0}", widenedCount);
        Console.WriteLine("Явне перетворення double у int: {0}", roundedScore);

        int checkedResult = checked(count + 5);
        int uncheckedResult = unchecked(count - 3);
        int? optionalNumber = null;
        Console.WriteLine("checked: {0}, unchecked: {1}", checkedResult, uncheckedResult);
        Console.WriteLine("Nullable int має значення: {0}", optionalNumber.HasValue);
        Console.WriteLine("Версія .NET: {0}", Environment.Version);

        string name = "не вказано";
        int age = 0;
        bool ageEntered = false;
        bool isRunning = true;

        while (isRunning)
        {
            Console.WriteLine();
            Console.WriteLine("Меню:");
            Console.WriteLine("1 — ввести ім’я");
            Console.WriteLine("2 — ввести вік через Parse");
            Console.WriteLine("3 — ввести вік через TryParse");
            Console.WriteLine("4 — показати ім’я та вік, помножений на 2");
            Console.WriteLine("0 — завершити роботу");
            Console.Write("Ваш вибір: ");

            int choice;
            if (!int.TryParse(Console.ReadLine(), out choice))
            {
                Console.WriteLine("Введіть номер пункту меню.");
                continue;
            }

            switch (choice)
            {
                case 1:
                    Console.Write("Введіть ім’я: ");
                    name = Console.ReadLine();
                    Console.WriteLine("Ім’я збережено: {0}", name);
                    break;

                case 2:
                    Console.Write("Введіть вік (Parse): ");
                    // Parse навмисно не перехоплює помилку некоректного введення.
                    age = int.Parse(Console.ReadLine());
                    ageEntered = true;
                    Console.WriteLine("Вік, помножений на 2: {0}", (long)age * 2);
                    break;

                case 3:
                    Console.Write("Введіть вік (TryParse): ");
                    int parsedAge;
                    if (int.TryParse(Console.ReadLine(), out parsedAge))
                    {
                        age = parsedAge;
                        ageEntered = true;
                        Console.WriteLine("Вік, помножений на 2: {0}", (long)age * 2);
                    }
                    else
                    {
                        Console.WriteLine("Помилка: потрібно ввести ціле число.");
                    }
                    break;

                case 4:
                    Console.WriteLine("Ім’я: {0}", name);
                    if (ageEntered)
                    {
                        Console.WriteLine("Вік, помножений на 2: {0}", (long)age * 2);
                    }
                    else
                    {
                        Console.WriteLine("Вік ще не введено.");
                    }
                    break;

                case 0:
                    isRunning = false;
                    Console.WriteLine("Роботу завершено.");
                    break;

                default:
                    Console.WriteLine("Такого пункту меню немає.");
                    break;
            }
        }
    }
}
