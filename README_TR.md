# ACRMapGenerator – Editor / side-road integration bundle

Bu paket, yüklediğin `sahne-gravel.zip`, `yan-yol.patch`, `yan-yol-genislik.patch` ve dört tam kaynak dosyasından oluşturulmuştur. GitHub'a herhangi bir commit/push yapılmadı.

## İçerik

### Manuel sahne nesneleri

`sahne-gravel.zip` içindeki manuel yerleştirme sistemi ve ilişkili dosyalar korunmuştur:

- Oyun evleri, kulübeler, ahırlar, garajlar ve depolar
- Rally arch / gantry modelleri ve farklı görünüşleri
- 1 m, 2 m ve 3 m kaya seçenekleri
- 2 m ve 3 m devrilmiş dal
- Harita üzerinde yerleştirme, taşıma, silme; stage dosyasına kaydetme ve 3D önizleme bağlantıları

### Oyun ağacı seçenekleri

Harita editöründeki Props → Trees seçicisine 12 yeni oyun-ağacı ailesi eklendi. Önceden bulunan Olive ve Cypress ile birlikte 14 belirli aile bulunuyor:

`Black maple`, `Blackpine`, `Wild cypress`, `Larch`, `Silver birch`, `Spruce`, `Monte Carlo spruce`, `Sweden spruce`, `Wales spruce`, `Aleppo pine`, `Fig tree`, `Smoke tree`, `Olive`, `Cypress`.

Bu seçenekler genel `broadleaf` / `conifer` etiketlerine düşmez; `export/scenery.py` içindeki `HAND_TREES` haritası gerçek oyun mesh kimliklerine bağlar. 14 aile için toplam 104 benzersiz mesh kimliği kullanılır. 3D sahne önizlemesi ağaçları türün geniş yapraklı/ibreli siluetiyle gösterir; nihai oyun export'u seçilen aileye ait meshlerden birini kullanır.

### Yan yollar

Dört tam dosya, gönderdiğin patch'lerin hedef içerikleriyle eşleşen sürümlerden alınmıştır:

- `builder/tools/acr-ref/RoadLooks.cs`
- `builder/tools/acr-ref/StageBuild.cs`
- `src/acr_map_generator/process/junctions.py`
- `src/acr_map_generator/process/surface.py`

Çizilmiş yan yolların yüzeyleri kendi türlerinde tutulur. Genişlik varsayılanı `SIDE_DRAWN_WIDTH_M = 3.0 m`; kenar yumuşatma payı `OUTLINE_SIGMA = 1.2 m`.

Ham patch dosyaları da karşılaştırma için `patches/` klasöründe duruyor.

## Fly banner / jump önü pankartı notu

`Editor-improvement` dalındaki kontrol edilen oyun varlık kayıtlarında (`export/game_assets.py`, `export/rally_objects.py`, `builder/config/visuals.toml`) `FlyBanner`, sponsor bayrağı veya benzeri bir 3D mesh yolu kayıtlı bulunamadı. `builder/assets/rally-plate/` altındaki `banner-wide-*` ve `banner-round-*` dosyaları 2D rally-plate görselleri; bunları 3D pankart modeli gibi kullanmak doğru olmaz. `jump_measure` ise atlayıştan sonraki mesafeyi gösteren küçük ölçüm levhasıdır, reklam pankartı değildir. Bu nedenle geçersiz bir oyun asset yolu eklenmedi.

Gerçek Fly Banner modelinin oyun içindeki mesh adı veya asset path'i bulunduğunda aynı manuel yerleştirme sistemine, özellikle jump noktalarının önüne konumlandırılacak şekilde eklenebilir.

## Hedef dal / birleştirme uyarısı

Paket hazırlanırken `iceone88/ACRMapGenerator` deposundaki `Editor-improvement` dalı `c2a5216d27d3c067f85974eb5bcc713330b057e3` commit'indeydi.

Önemli: `sahne-gravel.zip` içindeki 25 dosyanın Git blob kimlikleri bu commit'teki aynı yolların blob kimlikleriyle birebir aynı değil. Bu dosyalar ZIP'teki sahne düzenleme kaynaklarının tam dosya kopyalarıdır; bu nedenle GitHub'a tek tek yüklemeden önce mevcut dal ile diff/compare yap. Özellikle LiDAR, centreline ve scenery ile ortak dosyalarda dalda daha sonra yapılmış yerel değişiklikleri koru. Bu pakette `terrain_mesh.py`, LiDAR/centreline üretim modülleri veya oyun varlık kataloğu (`game_assets.py`) değiştirilmedi.

Yan-yol için eklenen dört tam dosya ise gönderdiğin patch'lerin hedef blob önekleriyle eşleşir:

- `RoadLooks.cs`: `78f7356d`
- `StageBuild.cs`: `688e3ca0`
- `junctions.py`: `b8025c1f`
- `surface.py`: `b01e3e9b`

## Kontroller

Bu ortamda tamamlanan kontroller:

- Paket içindeki Python dosyalarında `compileall` başarılı.
- JavaScript dosyalarında `node --check` başarılı.
- Paket içindeki JSON dosyalarının tamamı geçerli JSON olarak parse edildi.
- 14 ağaç ailesi için Pydantic model doğrulaması başarılı.
- Eklenen 104 mesh kimliğinin tamamı `Editor-improvement` dalındaki oyun varlık kataloğunda kayıtlı isimlerle eşleşiyor.

Tam `pytest` paketi çalıştırılmadı; yüklenen ZIP tam depo değil, mevcut dalın tüm modüllerini/bağımlılıklarını içermiyor. C# derlemesi de .NET SDK bu ortamda bulunmadığı için yapılmadı. Son testleri kendi tam branch kopyanda çalıştırmalısın.
