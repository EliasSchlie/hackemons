using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using System;
using UnityEngine.Experimental.Rendering.Universal;

public class LightController : MonoBehaviour
{
    public Light2D Lamp;
    public Dictionary<int, List<float>> WhichFrequencyToCollor = new Dictionary<int, List<float>> {
        { -1, new List<float> { 1f, 1f, 1f } },
        { 1, new List<float> { 1f, 0f, 0f }  }, // Red = anger
        { 2, new List<float> { 0f, 1f, 0f } },     // Green = etc.
        { 3, new List<float> { 0f, 0f, 1f } },      // Blue
        { 4, new List<float> { 1f, 1f, 0f } },      // Yellow
        { 5, new List<float> { 1f, 0f, 1f } },      // Magenta
        { 6, new List<float> { 0f, 1f, 1f } },      // Cyan
        { 7, new List<float> { 1f, 0.5f, 0f } },    // Orange
        { 8, new List<float> { 0.5f, 0f, 0.5f } },  // Purple
    };

    public void DancingRobot()
    {

    }

    //frequency output 5 to 30 
    public void LightSynchronisation(float FrequencyEEG1, float FrequencyEEG2, int EmotionEEG1 = -1, int EmotionEEG2 = -1)
    {
        float FrequencyDifference = Math.Abs(FrequencyEEG1 - FrequencyEEG2);
        float Percentage = FrequencyDifference / 30.0f;
        float LightIntensity = (1.0f - Percentage) * 8.0f;

        Lamp.intensity = LightIntensity;
        float C1 = WhichFrequencyToCollor[EmotionEEG1][0] + WhichFrequencyToCollor[EmotionEEG2][0];
        float C2 = WhichFrequencyToCollor[EmotionEEG1][1] + WhichFrequencyToCollor[EmotionEEG2][1];
        float C3 = WhichFrequencyToCollor[EmotionEEG1][2] + WhichFrequencyToCollor[EmotionEEG2][2];
        Lamp.color = new Color(C1, C2, C3);
        if (LightIntensity > 6)
        {
            DancingRobot();
        }
    }

    // Start is called before the first frame update
    void Start()
    {
        
    }

    // Update is called once per frame
    void Update()
    {
        if (Input.GetKey(KeyCode.UpArrow))
        {
            Lamp.intensity += 0.5f * Time.deltaTime;
        }

        // Verlaag helderheid
        if (Input.GetKey(KeyCode.DownArrow))
        {
            Lamp.intensity -= 0.5f * Time.deltaTime;
        }

        // Verander kleur met toetsen
        if (Input.GetKeyDown(KeyCode.R))
        {
            Lamp.color = Color.red;
        }
            
        if (Input.GetKeyDown(KeyCode.W))
        {
            Lamp.color = Color.white;
        }
    }
}
