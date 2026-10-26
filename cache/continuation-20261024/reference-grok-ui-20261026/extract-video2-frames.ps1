$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Editing.MediaClip,Windows.Media.Editing,ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Editing.MediaComposition,Windows.Media.Editing,ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.ImageStream,Windows.Graphics,ContentType=WindowsRuntime] | Out-Null
$script:awaitMethod=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Await-Video($Operation,$ResultType) { $task=$script:awaitMethod.MakeGenericMethod($ResultType).Invoke($null,@($Operation)); $task.Wait(); return $task.Result }
$video='C:\Users\NSDAA\.codex\codex-remote-attachments\01a16a93-42c6-70e2-b1fe-e906acd06b6e\79E0A06D-CAAF-4F7B-A064-66EA085FD208\1-ssstwitter.com_1793034502649.mp4'
$outdir='C:\Users\NSDAA\CRYPTO\.cache\continuation-20261024\reference-grok-ui-20261026\video2'
$file=Await-Video ([Windows.Storage.StorageFile]::GetFileFromPathAsync($video)) ([Windows.Storage.StorageFile])
$clip=Await-Video ([Windows.Media.Editing.MediaClip]::CreateFromFileAsync($file)) ([Windows.Media.Editing.MediaClip])
$composition=New-Object Windows.Media.Editing.MediaComposition
[System.Collections.Generic.ICollection[Windows.Media.Editing.MediaClip]].GetMethod('Add').Invoke($composition.Clips,@($clip))
$props=$clip.GetVideoEncodingProperties()
$duration=$clip.OriginalDuration.TotalSeconds
$scale=[Math]::Min(1,1280.0/[Math]::Max($props.Width,$props.Height))
$width=[int][Math]::Round($props.Width*$scale); $height=[int][Math]::Round($props.Height*$scale)
$frames=@(); $index=0
foreach($fraction in @(0.1,0.35,0.6,0.9)) {
 $index++; $time=$duration*$fraction
 $img=Await-Video ($composition.GetThumbnailAsync([TimeSpan]::FromSeconds($time),$width,$height,[Windows.Media.Editing.VideoFramePrecision]::NearestFrame)) ([Windows.Graphics.Imaging.ImageStream])
 $target=Join-Path $outdir ('frame-'+$index+'.jpg')
 if(Test-Path -LiteralPath $target) { throw 'Preserve existing frame' }
 $input=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($img)
 $output=[System.IO.File]::Open($target,[System.IO.FileMode]::CreateNew)
 try { $input.CopyTo($output) } finally { $output.Dispose(); $input.Dispose(); $img.Dispose() }
 $frames+=@{path=$target;second=$time}
}
$meta=@{source=$video;duration_s=$duration;width=$props.Width;height=$props.Height;frame_width=$width;frame_height=$height;frames=$frames}
$meta | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $outdir 'video-metadata.json') -Encoding UTF8
$meta | ConvertTo-Json -Depth 5
