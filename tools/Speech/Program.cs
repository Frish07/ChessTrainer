using System.Speech.Synthesis;

// SAPI uses installed Windows voices. No network or AI API is required.
// Startup probe verifies the packaged CLR and speech assembly; no audio device needed.
if (args.Length == 1 && args[0] == "--probe")
{
    Console.WriteLine(typeof(SpeechSynthesizer).FullName);
    return 0;
}
if (args.Length != 1 || string.IsNullOrWhiteSpace(args[0])) return 2;
try
{
    using var speaker = new SpeechSynthesizer();
    var russian = speaker.GetInstalledVoices()
        .FirstOrDefault(v => v.Enabled && v.VoiceInfo.Culture.TwoLetterISOLanguageName == "ru");
    if (russian != null) speaker.SelectVoice(russian.VoiceInfo.Name);
    speaker.Rate = -1;
    speaker.Speak(args[0]);
    return 0;
}
catch (Exception error)
{
    Console.Error.WriteLine(error.Message);
    return 1;
}
