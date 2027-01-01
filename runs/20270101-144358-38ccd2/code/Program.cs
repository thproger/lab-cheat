using System;

class Program
{
    static void Main()
    {
        string studentName = string.Empty;
        int age = 0;
        bool hasAge = false;

        int number = 25;
        System.Int32 anotherNumber = 30;
        float temperature = 21.5f;
        System.Single anotherTemperature = 18.5f;
        var courseName = "C# basics";

        double implicitConversion = number;
        double decimalNumber = 12.75;
        int explicitConversion = (int)decimalNumber;

        Console.WriteLine("Basic data types and conversions:");
        Console.WriteLine("int: {0}, System.Int32: {1}", number, anotherNumber);
        Console.WriteLine("float: {0}, System.Single: {1}", temperature, anotherTemperature);
        Console.WriteLine("var: {0}", courseName);
        Console.WriteLine("Implicit conversion from int to double: {0}", implicitConversion);
        Console.WriteLine("Explicit conversion from double to int: {0}", explicitConversion);
        Console.WriteLine();

        bool isRunning = true;

        while (isRunning)
        {
            Console.WriteLine("Menu:");
            Console.WriteLine("1 - Enter name");
            Console.WriteLine("2 - Enter age using Parse (invalid input ends the program)");
            Console.WriteLine("3 - Enter age using TryParse");
            Console.WriteLine("0 - Exit");
            Console.Write("Choose an option: ");

            string choice = Console.ReadLine();

            switch (choice)
            {
                case "1":
                    Console.Write("Enter name: ");
                    studentName = Console.ReadLine();
                    Console.WriteLine("Name saved: {0}", studentName);
                    break;

                case "2":
                    Console.Write("Enter age: ");
                    age = int.Parse(Console.ReadLine());
                    hasAge = true;
                    PrintStudentInfo(studentName, age, hasAge);
                    break;

                case "3":
                    Console.Write("Enter age: ");
                    int parsedAge;
                    if (int.TryParse(Console.ReadLine(), out parsedAge))
                    {
                        age = parsedAge;
                        hasAge = true;
                        PrintStudentInfo(studentName, age, hasAge);
                    }
                    else
                    {
                        Console.WriteLine("Invalid age. Please enter a whole number.");
                    }
                    break;

                case "0":
                    isRunning = false;
                    Console.WriteLine("Program finished.");
                    break;

                default:
                    Console.WriteLine("Unknown menu option. Try again.");
                    break;
            }

            Console.WriteLine();
        }
    }

    static void PrintStudentInfo(string studentName, int age, bool hasAge)
    {
        string nameToPrint = string.IsNullOrEmpty(studentName) ? "(not entered)" : studentName;
        Console.WriteLine("Name: {0}", nameToPrint);

        if (hasAge)
        {
            Console.WriteLine("Age: {0}", age);
            Console.WriteLine("Age multiplied by two: {0}", age * 2);
        }
    }
}
