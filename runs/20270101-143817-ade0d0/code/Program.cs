using System;

class Program
{
    static void Main()
    {
        int studentAge = 20;
        System.Single height = 1.75f;
        double weight = 68.5;
        System.Boolean isStudent = true;
        var courseName = "Інженерія програмного забезпечення";

        // Неявне перетворення int у double та явне перетворення double у int.
        double implicitConversion = studentAge;
        int explicitConversion = (int)weight;

        byte checkedValue = checked((byte)100);
        byte uncheckedValue = unchecked((byte)300);
        int? optionalAge = null;

        Console.WriteLine("Приклади типів даних C# і .NET:");
        Console.WriteLine("int: {0}, System.Single: {1}, double: {2}, System.Boolean: {3}",
            studentAge, height, weight, isStudent);
        Console.WriteLine("var: {0}", courseName);
        Console.WriteLine("Перетворення: int у double = {0}; double у int = {1}",
            implicitConversion, explicitConversion);
        Console.WriteLine("checked byte: {0}; unchecked byte: {1}", checkedValue, uncheckedValue);
        Console.WriteLine("Nullable int: {0}", optionalAge.HasValue ? optionalAge.Value.ToString() : "null");
        Console.WriteLine("Операційна система: {0}", Environment.OSVersion);
        Console.WriteLine("Версія .NET: {0}", Environment.Version);
        Console.WriteLine();

        bool isRunning = true;
        while (isRunning)
        {
            Console.WriteLine("Меню:");
            Console.WriteLine("1 — Ввести ім’я");
            Console.WriteLine("2 — Ввести вік (Parse)");
            Console.WriteLine("3 — Ввести вік (TryParse)");
            Console.WriteLine("0 — Завершити роботу");
            Console.Write("Ваш вибір: ");

            string choice = Console.ReadLine();
            Console.WriteLine();

            switch (choice)
            {
                case "1":
                    Console.Write("Введіть ім’я: ");
                    string name = Console.ReadLine();
                    Console.WriteLine("Вітаю, {0}!", name);
                    break;

                case "2":
                    Console.Write("Введіть вік: ");
                    string ageTextForParse = Console.ReadLine();
                    int parsedAge = int.Parse(ageTextForParse);
                    Console.WriteLine("Вік: {0}; вік, збільшений удвічі: {1}",
                        parsedAge, parsedAge * 2);
                    break;

                case "3":
                    Console.Write("Введіть вік: ");
                    string ageTextForTryParse = Console.ReadLine();
                    int tryParsedAge;
                    if (int.TryParse(ageTextForTryParse, out tryParsedAge))
                    {
                        Console.WriteLine("Вік: {0}; вік, збільшений удвічі: {1}",
                            tryParsedAge, tryParsedAge * 2);
                    }
                    else
                    {
                        Console.WriteLine("Помилка: введіть вік цілим числом.");
                    }
                    break;

                case "0":
                    isRunning = false;
                    Console.WriteLine("Роботу завершено.");
                    break;

                default:
                    Console.WriteLine("Невідомий пункт меню.");
                    break;
            }

            Console.WriteLine();
        }
    }
}
