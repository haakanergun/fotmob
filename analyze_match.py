import pandas as pd
import numpy as np
from sofascore import process_match
import os

# Gemini API için gerekli importlar
# Bu kodun çalışması için aşağıdaki bağımlılıkları yüklemeniz gerekir:
# pip install google-genai

from google import genai
from google.genai import types



def combine_dataframes(df_match, df_perf, df_lineup):
    """
    Üç DataFrame'i tek bir DataFrame'de birleştirir.
    Her bölüm arasına tanımlayıcı satır ekler.
    """
    all_columns = list(set(
        list(df_match.columns) + 
        list(df_perf.columns) + 
        list(df_lineup.columns)
    ))
    combined_df = pd.DataFrame(columns=all_columns)
    # df_match için bölüm başlığını ve veriyi ekle
    # Sadece df_match'in orijinal sütunlarında başlık göster, diğerleri NaN olsun
    section_marker_match_dict = {col: "=== MAÇ DETAYLARI ===" if col in df_match.columns else np.nan for col in all_columns}
    section_marker_match = pd.DataFrame([section_marker_match_dict])
    combined_df = pd.concat([combined_df, section_marker_match], ignore_index=True)
    combined_df = pd.concat([combined_df, df_match.reindex(columns=all_columns)], ignore_index=True)
    
    empty_row = pd.DataFrame([{col: np.nan for col in all_columns}])
    combined_df = pd.concat([combined_df, empty_row], ignore_index=True)
    
    # df_perf için bölüm başlığını ve veriyi ekle
    section_marker_perf_dict = {col: "=== PERFORMANS GEÇMİŞİ ===" if col in df_perf.columns else np.nan for col in all_columns}
    section_marker_perf = pd.DataFrame([section_marker_perf_dict])
    combined_df = pd.concat([combined_df, section_marker_perf], ignore_index=True)
    combined_df = pd.concat([combined_df, df_perf.reindex(columns=all_columns)], ignore_index=True)
    
    combined_df = pd.concat([combined_df, empty_row], ignore_index=True)
    
    # df_lineup için bölüm başlığını ve veriyi ekle
    section_marker_lineup_dict = {col: "=== KADROLAR VE İSTATİSTİKLER ===" if col in df_lineup.columns else np.nan for col in all_columns}
    section_marker_lineup = pd.DataFrame([section_marker_lineup_dict])
    combined_df = pd.concat([combined_df, section_marker_lineup], ignore_index=True)
    combined_df = pd.concat([combined_df, df_lineup.reindex(columns=all_columns)], ignore_index=True)
    
    return combined_df

def generate_predictions_with_gemini(prompt_text: str):
    """
    Verilen prompt ile Gemini API'sine istek gönderir ve sonuçları yazdırır.
    """
    api_key = 'AIzaSyAyPAwDce0IfEarDIiQ-y3cNcsqjzxFiBo'
    if not api_key:
        print("Hata: API anahtarı bulunamadı.")
        print("Lütfen API anahtarınızı ayarlayın ve tekrar deneyin.")
        return

    try:
        # Örnek koddaki gibi Client oluşturuyoruz
        client = genai.Client(
            api_key=api_key,
        )

        # Model adını örnek koddaki gibi kullanıyoruz
        model = "models/gemini-2.5-pro-exp-03-25" # Ücretsiz kota sunulan model
        
        # Örnek koddaki gibi içerik oluşturuyoruz
        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(text=prompt_text),
                ],
            ),
        ]
        
        # Örnek koddaki gibi araçları ve config'i tanımlıyoruz (no browsing)
        tools = []
        
        generate_content_config = types.GenerateContentConfig(
            tools=tools,
            response_mime_type="text/plain",
        )

        print("\n=== GEMINI TAHMİNLERİ BAŞLIYOR ===\n")
        
        # Örnek koddaki gibi stream API çağrısını yapıyoruz
        for chunk in client.models.generate_content_stream(
            model=model,
            contents=contents,
            config=generate_content_config,
        ):
            if hasattr(chunk, 'text'):  # chunk.text özelliği var mı kontrol ediyoruz
                print(chunk.text, end="")
            elif hasattr(chunk, 'parts'):  # bazı sürümlerde chunk.parts kullanılabilir
                for part in chunk.parts:
                    if hasattr(part, 'text'):
                        print(part.text, end="")
        
        print("\n\n=== GEMINI TAHMİNLERİ SONA ERDİ ===")

    except Exception as e:
        print(f"Gemini API çağrısı sırasında bir hata oluştu: {e}")
        print("Lütfen API anahtarınızın doğru olduğundan ve 'google-genai' kütüphanesinin güncel olduğundan emin olun.")

def main(match_id):
     # Analiz edilecek maç ID'si

    try:
        df_match, df_perf, df_lineup = process_match(match_id)
    except Exception as e:
        print(f"process_match fonksiyonu çağrılırken hata oluştu: {e}")
        print("Test için örnek DataFrame'ler oluşturuluyor.")
        df_match = pd.DataFrame({'match_id': [match_id], 'home_team': ['Team A'], 'away_team': ['Team B'], 'date': ['2024-07-30']})
        df_perf = pd.DataFrame({'team': ['Team A', 'Team B'], 'last_5_wins': [3, 2], 'goals_for_avg': [1.5, 1.2]})
        df_lineup = pd.DataFrame({'player_name': ['Player1', 'Player2'], 'team': ['Team A', 'Team B'], 'position': ['Forward', 'Midfielder'], 'sofascore_rating': [7.5, 7.2]})

    # Pandas DataFrame'lerinin tüm satır ve sütunlarını göstermesi için ayarlar
    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', 2000)
    pd.set_option('display.max_colwidth', None)

    # DataFrame'leri CSV formatında elde et (virgülle ayrılmış)
    df_match_str = df_match.to_csv(index=False)
    df_perf_str = df_perf.to_csv(index=False)
    df_lineup_str = df_lineup.to_csv(index=False)

    # Load v4 prompt template from file
    prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "betting_analyst_v4.md")
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            prompt_template = f.read()
    except Exception as e:
        print(f"Prompt dosyası okunamadı: {e}")
        return

    gemini_user_prompt = f"""{prompt_template}

---

# MATCH DATA FOR ANALYSIS

## MATCH DETAILS
```csv
{df_match_str}
```

## PERFORMANCE HISTORY
```csv
{df_perf_str}
```

## LINEUPS AND PLAYER STATS
```csv
{df_lineup_str}
```

---

Now analyze this match data and provide your betting recommendations following the framework above.
"""

    # Gemini API'sini çağırarak tahminleri üret
    print("\nGemini API'sine istek gönderiliyor...")
    # Aşağıdaki satır AI'a soru sormayı devre dışı bırakır, sadece prompt oluşturulur
    # generate_predictions_with_gemini(gemini_user_prompt)
    # Oluşturulan prompt'u göster
    print("\n=== OLUŞTURULAN PROMPT ===\n")
    print(gemini_user_prompt)
    print("\n=== PROMPT SONU ===\n")

if __name__ == "__main__":
    main(match_id = 14109765)
